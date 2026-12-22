
import asyncio
import json
import os
import sys
import threading
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import grpc
import jwt
from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

SERVICE_A_DIR = Path(__file__).resolve().parent
if str(SERVICE_A_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_A_DIR))

import availability_pb2  # noqa: E402
import availability_pb2_grpc  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = Path(
    os.environ.get(
        "ASSIGNMENT_CONFIG_PATH",
        REPO_ROOT / "config" / "assignment-config.json",
    )
)
GRPC_TARGET = os.environ.get("SERVICE_B_GRPC_TARGET", "localhost:50051")


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


CONFIG = load_config(CONFIG_PATH)
MAX_ACTIVE_COPIES = int(
    CONFIG.get("businessRule", {}).get("maxActiveCopiesPerBorrower", 3)
)
VALID_RESOURCES = {
    str(resource["resourceId"])
    for resource in CONFIG.get("initialResources", [])
}


class LoanCreateRequest(BaseModel):
    borrower_id: str = Field(..., min_length=1, examples=["B-101"])
    resource_id: str = Field(..., min_length=1, examples=["4266-R1"])
    quantity: int = Field(..., ge=1, le=3, examples=[1])


class LoanUpdateRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=3, examples=[2])


class LoanStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loans: dict[str, dict[str, Any]] = {}

    def reset(self) -> None:
        with self._lock:
            self._loans.clear()

    def active_copies_for_borrower(
        self,
        borrower_id: str,
        exclude_loan_id: str | None = None,
    ) -> int:
        with self._lock:
            total = 0

            for loan_id, loan in self._loans.items():
                if exclude_loan_id and loan_id == exclude_loan_id:
                    continue

                if (
                    loan["status"] == "ACTIVE"
                    and loan["borrower_id"] == borrower_id
                ):
                    total += int(loan["quantity"])

            return total

    def create_loan(
        self,
        loan_id: str,
        borrower_id: str,
        resource_id: str,
        quantity: int,
        remaining_capacity: int,
    ) -> dict[str, Any]:
        with self._lock:
            record = {
                "loan_id": loan_id,
                "borrower_id": borrower_id,
                "resource_id": resource_id,
                "quantity": quantity,
                "status": "ACTIVE",
                "remaining_capacity": remaining_capacity,
            }

            self._loans[loan_id] = record
            return dict(record)

    def get_loan(self, loan_id: str) -> dict[str, Any] | None:
        with self._lock:
            loan = self._loans.get(loan_id)
            return dict(loan) if loan else None

    def update_loan_quantity(
        self,
        loan_id: str,
        new_quantity: int,
        remaining_capacity: int,
    ) -> dict[str, Any] | None:
        with self._lock:
            loan = self._loans.get(loan_id)

            if not loan:
                return None

            loan["quantity"] = new_quantity
            loan["remaining_capacity"] = remaining_capacity
            return dict(loan)

    def cancel_loan(
        self,
        loan_id: str,
        remaining_capacity: int,
    ) -> dict[str, Any] | None:
        with self._lock:
            loan = self._loans.get(loan_id)

            if not loan:
                return None

            loan["status"] = "CANCELLED"
            loan["remaining_capacity"] = remaining_capacity
            return dict(loan)


class SubscriptionHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[
            str,
            set[tuple[WebSocket, asyncio.AbstractEventLoop]],
        ] = {}

    def subscribe(
        self,
        resource_id: str,
        ws: WebSocket,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        with self._lock:
            self._subscribers.setdefault(resource_id, set()).add((ws, loop))

    def unsubscribe_all(self, ws: WebSocket) -> None:
        with self._lock:
            for resource_id in list(self._subscribers.keys()):
                self._subscribers[resource_id] = {
                    item
                    for item in self._subscribers[resource_id]
                    if item[0] is not ws
                }

                if not self._subscribers[resource_id]:
                    del self._subscribers[resource_id]

    def publish(
        self,
        resource_id: str,
        event_payload: dict[str, Any],
    ) -> None:
        with self._lock:
            targets = list(self._subscribers.get(resource_id, set()))

        message = json.dumps(event_payload)

        for ws, loop in targets:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    ws.send_text(message),
                    loop,
                )
                future.result(timeout=2.0)
            except Exception:
                self.unsubscribe_all(ws)


LOAN_STORE = LoanStore()
WS_HUB = SubscriptionHub()


def get_grpc_stub() -> availability_pb2_grpc.AvailabilityServiceStub:
    channel = grpc.insecure_channel(GRPC_TARGET)
    return availability_pb2_grpc.AvailabilityServiceStub(channel)


def decode_and_validate_token(token: str) -> dict[str, Any]:
    secret = os.environ.get("JWT_SECRET", "")
    issuer = os.environ.get("JWT_ISSUER", "scm-4266-auth")
    audience = os.environ.get("JWT_AUDIENCE", "scm-4266-api")

    if not secret:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="JWT_SECRET is not configured at runtime",
        )

    try:
        return jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "iss", "aud"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired JWT token: {exc}",
        ) from exc


bearer_scheme = HTTPBearer(auto_error=False)


def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict[str, Any]:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed Authorization Bearer token",
        )

    token = credentials.credentials

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty JWT token",
        )

    return decode_and_validate_token(token)


def require_admin(
    claims: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    if str(claims.get("role", "")).lower() != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required for this operation",
        )

    return claims


WSDL_XML = """<?xml version="1.0" encoding="UTF-8"?>
<definitions xmlns="http://schemas.xmlsoap.org/wsdl/"
             xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
             xmlns:tns="http://scm-4266.local/availability/soap"
             xmlns:xsd="http://www.w3.org/2001/XMLSchema"
             targetNamespace="http://scm-4266.local/availability/soap"
             name="AvailabilitySoapService">

  <types>
    <xsd:schema targetNamespace="http://scm-4266.local/availability/soap">
      <xsd:element name="GetAvailabilityRequest">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="resourceId" type="xsd:string"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
      <xsd:element name="GetAvailabilityResponse">
        <xsd:complexType>
          <xsd:sequence>
            <xsd:element name="resourceId" type="xsd:string"/>
            <xsd:element name="remainingCapacity" type="xsd:int"/>
            <xsd:element name="initialCapacity" type="xsd:int"/>
            <xsd:element name="statusMessage" type="xsd:string"/>
          </xsd:sequence>
        </xsd:complexType>
      </xsd:element>
    </xsd:schema>
  </types>

  <message name="GetAvailabilityInput">
    <part name="parameters" element="tns:GetAvailabilityRequest"/>
  </message>
  <message name="GetAvailabilityOutput">
    <part name="parameters" element="tns:GetAvailabilityResponse"/>
  </message>

  <portType name="AvailabilityPortType">
    <operation name="GetAvailability">
      <input message="tns:GetAvailabilityInput"/>
      <output message="tns:GetAvailabilityOutput"/>
    </operation>
  </portType>

  <binding name="AvailabilitySoapBinding" type="tns:AvailabilityPortType">
    <soap:binding style="document" transport="http://schemas.xmlsoap.org/soap/http"/>
    <operation name="GetAvailability">
      <soap:operation soapAction="http://scm-4266.local/availability/soap/GetAvailability"/>
      <input><soap:body use="literal"/></input>
      <output><soap:body use="literal"/></output>
    </operation>
  </binding>

  <service name="AvailabilitySoapService">
    <port name="AvailabilitySoapPort" binding="tns:AvailabilitySoapBinding">
      <soap:address location="http://localhost:8000/soap"/>
    </port>
  </service>
</definitions>
"""


def soap_fault_xml(fault_code: str, fault_string: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
  <soapenv:Body>
    <soapenv:Fault>
      <faultcode>{fault_code}</faultcode>
      <faultstring>{fault_string}</faultstring>
    </soapenv:Fault>
  </soapenv:Body>
</soapenv:Envelope>"""


def soap_success_xml(
    resource_id: str,
    remaining_capacity: int,
    initial_capacity: int,
    status_message: str,
) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"
                  xmlns:tns="http://scm-4266.local/availability/soap">
  <soapenv:Body>
    <tns:GetAvailabilityResponse>
      <tns:resourceId>{resource_id}</tns:resourceId>
      <tns:remainingCapacity>{remaining_capacity}</tns:remainingCapacity>
      <tns:initialCapacity>{initial_capacity}</tns:initialCapacity>
      <tns:statusMessage>{status_message}</tns:statusMessage>
    </tns:GetAvailabilityResponse>
  </soapenv:Body>
</soapenv:Envelope>"""


app = FastAPI(
    title="SCM-4266 Library Loan Service (Service A)",
    version="1.0.0",
    description=(
        "REST, SOAP 1.1, and WebSocket API for Library loans "
        "integrated with Service B gRPC availability."
    ),
)


@app.exception_handler(ValueError)
async def value_error_handler(
    _: Request,
    exc: ValueError,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "ServiceA.Loans",
        "namespace": str(CONFIG.get("namespace", "scm-4266")),
    }


@app.get("/ready")
def readiness() -> dict[str, Any]:
    resource_id = next(iter(VALID_RESOURCES), None)

    if resource_id is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No resources are configured",
        )

    channel = grpc.insecure_channel(GRPC_TARGET)

    try:
        stub = availability_pb2_grpc.AvailabilityServiceStub(channel)

        grpc_resp = stub.GetAvailability(
            availability_pb2.GetAvailabilityRequest(
                resource_id=resource_id,
            ),
            timeout=3.0,
        )

        if not grpc_resp.ok:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Service B is not ready: {grpc_resp.message}",
            )

        return {
            "status": "ready",
            "service": "ServiceA.Loans",
            "dependency": "ServiceB.Availability",
            "resource_id": grpc_resp.resource_id,
        }

    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service B is unavailable: {exc.details()}",
        ) from exc

    finally:
        channel.close()


@app.get("/wsdl")
def get_wsdl_route() -> Response:
    return Response(
        content=WSDL_XML,
        media_type="text/xml; charset=utf-8",
    )


@app.get("/soap")
def soap_get(wsdl: str | None = None) -> Response:
    return Response(
        content=WSDL_XML,
        media_type="text/xml; charset=utf-8",
    )


@app.post("/soap")
async def soap_post(request: Request) -> Response:
    body = await request.body()

    try:
        root = ET.fromstring(body.decode("utf-8"))
    except Exception:
        return Response(
            content=soap_fault_xml(
                "soapenv:Client",
                "Malformed SOAP XML payload",
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
            media_type="text/xml; charset=utf-8",
        )

    resource_id = ""

    for elem in root.iter():
        if elem.tag.endswith("resourceId") and elem.text:
            resource_id = elem.text.strip()
            break

    if not resource_id or resource_id not in VALID_RESOURCES:
        return Response(
            content=soap_fault_xml(
                "soapenv:Client",
                f"Invalid or unknown resourceId: '{resource_id}'",
            ),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            media_type="text/xml; charset=utf-8",
        )

    stub = get_grpc_stub()

    try:
        grpc_resp = stub.GetAvailability(
            availability_pb2.GetAvailabilityRequest(
                resource_id=resource_id,
            ),
            timeout=3.0,
        )
    except grpc.RpcError as exc:
        return Response(
            content=soap_fault_xml(
                "soapenv:Server",
                f"Service B gRPC error: {exc.details()}",
            ),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            media_type="text/xml; charset=utf-8",
        )

    if not grpc_resp.ok:
        return Response(
            content=soap_fault_xml(
                "soapenv:Client",
                grpc_resp.message,
            ),
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            media_type="text/xml; charset=utf-8",
        )

    return Response(
        content=soap_success_xml(
            grpc_resp.resource_id,
            grpc_resp.remaining_capacity,
            grpc_resp.initial_capacity,
            grpc_resp.message,
        ),
        status_code=status.HTTP_200_OK,
        media_type="text/xml; charset=utf-8",
    )


@app.post("/reset", status_code=status.HTTP_200_OK)
def reset_state(
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    stub = get_grpc_stub()

    try:
        resp = stub.ResetAvailability(
            availability_pb2.ResetAvailabilityRequest(),
            timeout=3.0,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service B gRPC unavailable during reset: {exc.details()}",
        ) from exc

    if not resp.ok:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=resp.message,
        )

    LOAN_STORE.reset()

    return {
        "ok": True,
        "message": "State reset in Service A and Service B",
    }


@app.post("/loans", status_code=status.HTTP_201_CREATED)
def create_loan(
    payload: LoanCreateRequest,
    _: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    borrower_id = payload.borrower_id.strip()
    resource_id = payload.resource_id.strip()
    quantity = int(payload.quantity)

    if resource_id not in VALID_RESOURCES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown resource_id: {resource_id}",
        )

    current_active = LOAN_STORE.active_copies_for_borrower(borrower_id)

    if current_active + quantity > MAX_ACTIVE_COPIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Business rule violated: borrower '{borrower_id}' "
                f"holds {current_active} active copies; requesting {quantity} "
                f"exceeds max limit of {MAX_ACTIVE_COPIES} active copies."
            ),
        )

    loan_id = f"LN-{uuid.uuid4().hex[:8].upper()}"
    stub = get_grpc_stub()

    try:
        grpc_resp = stub.ReserveCapacity(
            availability_pb2.CapacityOperationRequest(
                transaction_id=loan_id,
                resource_id=resource_id,
                quantity=quantity,
            ),
            timeout=3.0,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"gRPC reservation failed: {exc.details()}",
        ) from exc

    if not grpc_resp.ok:
        code = (
            status.HTTP_409_CONFLICT
            if "Insufficient capacity" in grpc_resp.message
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=code,
            detail=grpc_resp.message,
        )

    record = LOAN_STORE.create_loan(
        loan_id,
        borrower_id,
        resource_id,
        quantity,
        grpc_resp.remaining_capacity,
    )

    WS_HUB.publish(
        resource_id,
        {
            "transaction_id": loan_id,
            "resource_id": resource_id,
            "event_type": "LOAN_CREATED",
            "remaining_capacity": grpc_resp.remaining_capacity,
        },
    )

    return record


@app.get("/loans/{loan_id}", status_code=status.HTTP_200_OK)
def get_loan(
    loan_id: str,
    _: dict[str, Any] = Depends(require_auth),
) -> dict[str, Any]:
    loan = LOAN_STORE.get_loan(loan_id)

    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan '{loan_id}' not found",
        )

    return loan


@app.put("/loans/{loan_id}", status_code=status.HTTP_200_OK)
def update_loan(
    loan_id: str,
    payload: LoanUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    existing = LOAN_STORE.get_loan(loan_id)

    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan '{loan_id}' not found",
        )

    if existing["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only ACTIVE loans can be updated",
        )

    new_qty = int(payload.quantity)

    current_active_others = LOAN_STORE.active_copies_for_borrower(
        existing["borrower_id"],
        exclude_loan_id=loan_id,
    )

    if current_active_others + new_qty > MAX_ACTIVE_COPIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Business rule violated: borrower '{existing['borrower_id']}' "
                f"would hold {current_active_others + new_qty} active copies "
                f"(max {MAX_ACTIVE_COPIES})."
            ),
        )

    stub = get_grpc_stub()

    try:
        grpc_resp = stub.AdjustCapacity(
            availability_pb2.AdjustCapacityRequest(
                transaction_id=loan_id,
                resource_id=existing["resource_id"],
                new_quantity=new_qty,
            ),
            timeout=3.0,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"gRPC adjustment failed: {exc.details()}",
        ) from exc

    if not grpc_resp.ok:
        code = (
            status.HTTP_409_CONFLICT
            if "Insufficient capacity" in grpc_resp.message
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(
            status_code=code,
            detail=grpc_resp.message,
        )

    updated = LOAN_STORE.update_loan_quantity(
        loan_id,
        new_qty,
        grpc_resp.remaining_capacity,
    )

    assert updated is not None

    WS_HUB.publish(
        existing["resource_id"],
        {
            "transaction_id": loan_id,
            "resource_id": existing["resource_id"],
            "event_type": "LOAN_UPDATED",
            "remaining_capacity": grpc_resp.remaining_capacity,
        },
    )

    return updated


@app.delete("/loans/{loan_id}", status_code=status.HTTP_200_OK)
def delete_loan(
    loan_id: str,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    existing = LOAN_STORE.get_loan(loan_id)

    if not existing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan '{loan_id}' not found",
        )

    if existing["status"] != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Loan is already cancelled or inactive",
        )

    stub = get_grpc_stub()

    try:
        grpc_resp = stub.ReleaseCapacity(
            availability_pb2.ReleaseCapacityRequest(
                transaction_id=loan_id,
                resource_id=existing["resource_id"],
            ),
            timeout=3.0,
        )
    except grpc.RpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"gRPC release failed: {exc.details()}",
        ) from exc

    if not grpc_resp.ok:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=grpc_resp.message,
        )

    cancelled = LOAN_STORE.cancel_loan(
        loan_id,
        grpc_resp.remaining_capacity,
    )

    assert cancelled is not None

    WS_HUB.publish(
        existing["resource_id"],
        {
            "transaction_id": loan_id,
            "resource_id": existing["resource_id"],
            "event_type": "LOAN_CANCELLED",
            "remaining_capacity": grpc_resp.remaining_capacity,
        },
    )

    return cancelled


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token", "").strip()

    if not token:
        auth_header = websocket.headers.get("authorization", "")

        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1].strip()

    if not token:
        await websocket.close(
            code=4001,
            reason="Missing JWT token",
        )
        return

    try:
        decode_and_validate_token(token)
    except HTTPException as exc:
        await websocket.close(
            code=4003,
            reason=str(exc.detail),
        )
        return

    await websocket.accept()
    loop = asyncio.get_running_loop()

    try:
        while True:
            raw_text = await websocket.receive_text()

            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError:
                await websocket.send_text(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "Invalid JSON message",
                        }
                    )
                )
                continue

            action = str(data.get("action", "")).strip()
            resource_id = str(data.get("resource_id", "")).strip()

            if action != "subscribe":
                await websocket.send_text(
                    json.dumps(
                        {
                            "ok": False,
                            "error": "Unsupported action; expected 'subscribe'",
                        }
                    )
                )
                continue

            if resource_id not in VALID_RESOURCES:
                await websocket.send_text(
                    json.dumps(
                        {
                            "ok": False,
                            "error": f"Unknown resource_id: '{resource_id}'",
                        }
                    )
                )
                continue

            WS_HUB.subscribe(resource_id, websocket, loop)

            await websocket.send_text(
                json.dumps(
                    {
                        "ok": True,
                        "subscribed": True,
                        "resource_id": resource_id,
                    }
                )
            )

    except WebSocketDisconnect:
        WS_HUB.unsubscribe_all(websocket)

    except Exception:
        WS_HUB.unsubscribe_all(websocket)

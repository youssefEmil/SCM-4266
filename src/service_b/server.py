import json
import os
import threading
from concurrent import futures
from pathlib import Path

import grpc
import availability_pb2
import availability_pb2_grpc


def load_initial_capacities(config_path: Path) -> dict[str, int]:
    with config_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    capacities: dict[str, int] = {}
    for item in data.get("initialResources", []):
        res_id = str(item["resourceId"]).strip()
        cap = int(item["initialCapacity"])
        capacities[res_id] = cap
    return capacities


class AvailabilityState:
    def __init__(self, initial_capacities: dict[str, int]) -> None:
        self._lock = threading.Lock()
        self._initial_capacities = dict(initial_capacities)
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._remaining = dict(self._initial_capacities)
            self._active_reservations: dict[str, tuple[str, int]] = {}
            self._released_transactions: set[str] = set()

    def get_availability(self, resource_id: str) -> tuple[bool, str, int, int]:
        with self._lock:
            if resource_id not in self._remaining:
                return False, f"Unknown resource_id: {resource_id}", 0, 0
            return (
                True,
                "OK",
                self._remaining[resource_id],
                self._initial_capacities[resource_id],
            )

    def reserve(self, tx_id: str, resource_id: str, quantity: int) -> tuple[bool, str, int]:
        with self._lock:
            if not tx_id or not tx_id.strip():
                return False, "transaction_id is required", 0
            if resource_id not in self._remaining:
                return False, f"Unknown resource_id: {resource_id}", 0
            if quantity <= 0:
                return False, "quantity must be greater than 0", self._remaining[resource_id]
            if tx_id in self._active_reservations:
                return False, f"Transaction {tx_id} already has an active reservation", self._remaining[resource_id]
            if tx_id in self._released_transactions:
                return False, f"Transaction {tx_id} was already released", self._remaining[resource_id]

            current = self._remaining[resource_id]
            if quantity > current:
                return False, f"Insufficient capacity: requested {quantity}, available {current}", current

            self._remaining[resource_id] = current - quantity
            self._active_reservations[tx_id] = (resource_id, quantity)
            return True, "Reserved", self._remaining[resource_id]

    def adjust(self, tx_id: str, resource_id: str, new_quantity: int) -> tuple[bool, str, int]:
        with self._lock:
            if not tx_id or not tx_id.strip():
                return False, "transaction_id is required", 0
            if resource_id not in self._remaining:
                return False, f"Unknown resource_id: {resource_id}", 0
            if new_quantity <= 0:
                return False, "new_quantity must be greater than 0", self._remaining[resource_id]
            if tx_id not in self._active_reservations:
                return False, f"No active reservation found for transaction {tx_id}", self._remaining[resource_id]

            existing_res_id, old_qty = self._active_reservations[tx_id]
            if existing_res_id != resource_id:
                return False, "Cannot change resource_id during adjustment", self._remaining[resource_id]

            delta = new_quantity - old_qty
            current = self._remaining[resource_id]
            if delta > 0 and delta > current:
                return False, f"Insufficient capacity for adjustment: need {delta} more, available {current}", current

            self._remaining[resource_id] = current - delta
            self._active_reservations[tx_id] = (resource_id, new_quantity)
            return True, "Adjusted", self._remaining[resource_id]

    def release(self, tx_id: str, resource_id: str) -> tuple[bool, str, int]:
        with self._lock:
            if not tx_id or not tx_id.strip():
                return False, "transaction_id is required", 0
            if resource_id not in self._remaining:
                return False, f"Unknown resource_id: {resource_id}", 0
            if tx_id in self._released_transactions:
                return False, f"Duplicate release rejected for transaction {tx_id}", self._remaining[resource_id]
            if tx_id not in self._active_reservations:
                return False, f"No active reservation found for transaction {tx_id}", self._remaining[resource_id]

            existing_res_id, reserved_qty = self._active_reservations.pop(tx_id)
            if existing_res_id != resource_id:
                self._active_reservations[tx_id] = (existing_res_id, reserved_qty)
                return False, "Resource mismatch for transaction release", self._remaining[resource_id]

            self._remaining[resource_id] += reserved_qty
            self._released_transactions.add(tx_id)
            return True, "Released", self._remaining[resource_id]


class AvailabilityServicer(availability_pb2_grpc.AvailabilityServiceServicer):
    def __init__(self, state: AvailabilityState) -> None:
        self._state = state

    def GetAvailability(self, request, context):
        ok, msg, remaining, initial = self._state.get_availability(request.resource_id.strip())
        return availability_pb2.AvailabilityResponse(
            ok=ok,
            message=msg,
            resource_id=request.resource_id.strip(),
            remaining_capacity=remaining,
            initial_capacity=initial,
        )

    def ReserveCapacity(self, request, context):
        ok, msg, remaining = self._state.reserve(
            request.transaction_id.strip(),
            request.resource_id.strip(),
            int(request.quantity),
        )
        return availability_pb2.CapacityOperationResponse(
            ok=ok,
            message=msg,
            resource_id=request.resource_id.strip(),
            remaining_capacity=remaining,
        )

    def AdjustCapacity(self, request, context):
        ok, msg, remaining = self._state.adjust(
            request.transaction_id.strip(),
            request.resource_id.strip(),
            int(request.new_quantity),
        )
        return availability_pb2.CapacityOperationResponse(
            ok=ok,
            message=msg,
            resource_id=request.resource_id.strip(),
            remaining_capacity=remaining,
        )

    def ReleaseCapacity(self, request, context):
        ok, msg, remaining = self._state.release(
            request.transaction_id.strip(),
            request.resource_id.strip(),
        )
        return availability_pb2.CapacityOperationResponse(
            ok=ok,
            message=msg,
            resource_id=request.resource_id.strip(),
            remaining_capacity=remaining,
        )

    def ResetAvailability(self, request, context):
        self._state.reset()
        return availability_pb2.ResetAvailabilityResponse(
            ok=True,
            message="Availability reset to initial configuration",
        )


def serve() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    config_file = Path(os.environ.get("ASSIGNMENT_CONFIG_PATH", repo_root / "config" / "assignment-config.json"))
    port = int(os.environ.get("GRPC_PORT", "50051"))

    initial_caps = load_initial_capacities(config_file)
    state = AvailabilityState(initial_caps)

    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    availability_pb2_grpc.add_AvailabilityServiceServicer_to_server(AvailabilityServicer(state), server)
    server.add_insecure_port(f"[::]:{port}")
    server.start()
    print(f"[ServiceB] gRPC server listening on port {port} with resources: {initial_caps}", flush=True)
    server.wait_for_termination()


if __name__ == "__main__":
    serve()

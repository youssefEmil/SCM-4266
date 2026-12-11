# SCM-4266 — Library Multi-Service System

Multi-service **Library** system (`Service A: Loan` and `Service B: Copy availability`) implemented in Python and deployed on a local **kind** Kubernetes cluster under namespace `scm-4266`.

## Configuration & Business Rules

- **Assignment ID:** `4266` (`scm-4266`)
- **Project:** `Library`
- **Borrower Rule:** A borrower may hold no more than `3` active copies across all titles simultaneously.
- **Initial Resource Capacities:**
  - `4266-R1`: `4286`
  - `4266-R2`: `4291`
  - `4266-R3`: `4296`

## Architecture & Interfaces

- **Service B (`Copy availability` — gRPC):** Manages resource capacities (`GetAvailability`, `ReserveCapacity`, `AdjustCapacity`, `ReleaseCapacity`, `ResetAvailability`), enforces capacity checks, prevents duplicate releases, and preserves state on failure.
- **Service A (`Loan` — REST, SOAP 1.1/WSDL, WebSocket):**
  - **REST API:** `POST /loans`, `GET /loans/{id}`, `PUT /loans/{id}`, `DELETE /loans/{id}`, `POST /reset`, and `GET /health` protected with JWT (`iss`, `aud`, `exp`, signature) and role enforcement (`admin` required for `PUT`, `DELETE`, and `POST /reset`).
  - **SOAP 1.1 & WSDL:** `/soap`, `/soap?wsdl`, and `/wsdl` backed by Service B over gRPC, returning SOAP Faults for invalid or unknown resource IDs.
  - **WebSocket:** `/ws` protected by JWT, supporting JSON resource subscriptions and broadcasting event notifications (`LOAN_CREATED`, `LOAN_UPDATED`, `LOAN_CANCELLED`) with `transaction_id`, `resource_id`, `event_type`, and `remaining_capacity`.

## Quick Start (Docker & Kubernetes via kind)

1. Set runtime `JWT_SECRET` (do not hardcode secrets in tracked files):
   export JWT_SECRET="your-runtime-secret"
   ./scripts/run_all.sh

2. Forward Service A port and run end-to-end checks:
   kubectl port-forward svc/service-a -n scm-4266 8000:8000

   In another terminal:
   source .venv/bin/activate
   export JWT_SECRET="your-runtime-secret"
   python3 scripts/verify_e2e.py

# SCM-4266 — Client Scenarios & Diagrams

This documentation is organized by the three client types used to interact with the microservices system.


## Client Types — Overview

The system supports three types of clients. Each client uses a different communication protocol to interact with Service A.

```mermaid
flowchart TB
    User["User"]

    subgraph Clients["Client Types"]
        REST["REST Client<br/>Swagger UI"]
        SOAP["SOAP Client<br/>XML"]
        WS["WebSocket Client<br/>Real-Time"]
    end

    subgraph System["Microservices System"]
        A["Service A<br/>FastAPI — Loan Service"]
        B["Service B<br/>gRPC — Copy Availability"]
    end

    User --> REST
    User --> SOAP
    User --> WS

    REST -->|"REST / HTTP + JSON"| A
    SOAP -->|"SOAP / HTTP + XML"| A
    WS <-->|"WebSocket / JSON Messages"| A

    A -->|"gRPC / Protocol Buffers"| B
    B --> A
```

### Client Responsibilities

| Client | Protocol | Main Responsibility |
|---|---|---|
| REST Client — Swagger UI | REST / HTTP | Submit and test loan operations |
| SOAP Client | SOAP / XML | Request resource availability |
| WebSocket Client | WebSocket | Subscribe and receive real-time events |

---

## Client Scenarios

| Scenario | Client | Protocol | Main Purpose |
|---|---|---|---|
| 01 | Swagger UI | REST / HTTP | Create and manage loans |
| 02 | SOAP Client | SOAP / XML | Query resource availability |
| 03 | WebSocket Client | WebSocket | Receive real-time notifications |

## Scenario 1 — REST Client
[Open REST Client Diagrams](./01-REST-Client.md)

Swagger UI sends HTTP requests to Service A. Service A validates JWT authentication and permissions, processes loan operations, and communicates with Service B through gRPC.

## Scenario 2 — SOAP Client
[Open SOAP Client Diagrams](./02-SOAP-Client.md)

The SOAP client sends XML envelopes to Service A. Service A processes SOAP requests and calls Service B through gRPC.

## Scenario 3 — WebSocket Client
[Open WebSocket Client Diagrams](./03-WebSocket-Client.md)

The WebSocket client authenticates, subscribes to a resource, and receives real-time events published by WS_HUB when loan operations occur.

## Shared Infrastructure

- Service A: FastAPI Loan Service.
- Service B: gRPC Copy Availability Service.
- Kubernetes: Deploys and connects both services.
- JWT: Authentication and authorization.
- WS_HUB: Internal WebSocket connection manager.


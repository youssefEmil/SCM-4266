# SCM-4266 — Client Scenarios & Diagrams

This documentation is organized by the three client types used to interact with the microservices system.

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


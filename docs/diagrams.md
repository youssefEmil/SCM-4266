# SCM-4266 — Complete Project Diagrams

## 1. System Architecture

```mermaid
flowchart TB
    User["User / Client"]
    Swagger["Swagger UI"]
    SOAP["SOAP Client"]
    WS["WebSocket Client"]

    subgraph K8S["Kubernetes Cluster: scm-4266"]
        subgraph A["Service A: Loan Service"]
            FastAPI["FastAPI Application"]
            Auth["JWT Authentication and Authorization"]
            Hub["WS_HUB"]
        end

        subgraph B["Service B: Copy Availability"]
            GRPC["gRPC Server"]
            Capacity["Capacity Management"]
        end
    end

    User --> Swagger
    User --> SOAP
    User --> WS

    Swagger -->|"REST / HTTP + JWT"| FastAPI
    SOAP -->|"SOAP / XML"| FastAPI
    WS <-->|"WebSocket"| FastAPI

    FastAPI --> Auth
    FastAPI -->|"gRPC"| GRPC
    GRPC --> Capacity
    FastAPI --> Hub
    Hub -->|"Push Events"| WS
```

## 2. Kubernetes Deployment Architecture

```mermaid
flowchart TB
    Developer["Developer"]
    PF["kubectl port-forward"]

    subgraph Cluster["Kind Kubernetes Cluster"]
        subgraph NS["Namespace: scm-4266"]
            SA["Service A Service<br/>Port 8000"]
            SB["Service B Service<br/>Port 50051"]
            PA["Service A Pod<br/>FastAPI"]
            PB["Service B Pod<br/>gRPC"]
            Secret["Kubernetes Secret<br/>JWT_SECRET"]
        end
    end

    Developer --> PF
    PF -->|"localhost:8000"| SA
    SA --> PA
    PA -->|"Internal DNS :50051"| SB
    SB --> PB
    Secret -.->|"Environment Variable"| PA
```

## 3. REST API — Create Loan

```mermaid
sequenceDiagram
    actor User
    participant Swagger as Swagger UI
    participant A as Service A
    participant Auth as JWT Security
    participant B as Service B

    User->>Swagger: Submit POST /loans
    Swagger->>A: HTTP Request + Bearer JWT
    A->>Auth: Verify JWT
    Auth-->>A: Token Valid
    A->>Auth: Check Permissions
    Auth-->>A: Permission Granted
    A->>A: Validate Request Body
    A->>B: gRPC ReserveCapacity
    B->>B: Check and Reserve Capacity
    B-->>A: Reservation Result
    A->>A: Create Loan Record
    A-->>Swagger: HTTP 201 Created + JSON
    Swagger-->>User: Display Response
```

## 4. Authentication and Authorization

```mermaid
flowchart TD
    Start["Incoming API Request"]
    Token["Extract Bearer JWT"]
    Verify{"Is JWT Valid?"}
    Permission{"Does User Have Permission?"}
    Success["Continue to API Operation"]
    Unauthorized["401 Unauthorized"]
    Forbidden["403 Forbidden"]

    Start --> Token
    Token --> Verify
    Verify -->|"No"| Unauthorized
    Verify -->|"Yes"| Permission
    Permission -->|"No"| Forbidden
    Permission -->|"Yes"| Success
```

## 5. JWT Validation

```mermaid
flowchart LR
    Request["HTTP Request"]
    JWT["JWT"]
    Signature["Verify Signature"]
    Claims["Validate exp, iss, aud"]
    Identity["Authenticated Identity"]

    Request --> JWT
    JWT --> Signature
    Signature --> Claims
    Claims --> Identity
```

## 6. REST to gRPC Communication

```mermaid
sequenceDiagram
    participant Client as REST Client
    participant A as Service A
    participant B as Service B

    Client->>A: HTTP POST /loans
    A->>A: Authenticate and Validate
    A->>B: gRPC ReserveCapacity
    B->>B: Update Capacity
    B-->>A: gRPC Response
    A->>A: Create Loan
    A-->>Client: HTTP JSON Response
```

## 7. SOAP Request and Response

```mermaid
sequenceDiagram
    actor User
    participant Client as SOAP Client
    participant A as Service A
    participant B as Service B

    User->>Client: Request Availability
    Client->>A: POST /soap (XML Envelope)
    A->>A: Parse SOAP XML
    A->>A: Read GetAvailabilityRequest
    A->>B: gRPC GetAvailability
    B->>B: Read Capacity
    B-->>A: Availability Result
    A->>A: Build SOAP XML Response
    A-->>Client: HTTP 200 + SOAP XML
    Client-->>User: Display Availability
```

## 8. SOAP Message Structure

```mermaid
flowchart TD
    Envelope["SOAP Envelope"]
    Header["SOAP Header (Optional)"]
    Body["SOAP Body"]
    Request["SOAP Request"]
    Response["SOAP Response"]
    Fault["SOAP Fault"]

    Envelope --> Header
    Envelope --> Body
    Body --> Request
    Body --> Response
    Body --> Fault
```

## 9. SOAP Error Flow

```mermaid
sequenceDiagram
    participant Client as SOAP Client
    participant A as Service A
    participant B as Service B

    Client->>A: SOAP Request with Invalid Resource
    A->>A: Parse XML
    A->>B: gRPC GetAvailability
    B-->>A: Invalid Resource Result
    A->>A: Build SOAP Fault
    A-->>Client: SOAP Fault Response
```

## 10. WebSocket Connection and Subscription

```mermaid
sequenceDiagram
    actor User
    participant Client as WebSocket Client
    participant A as Service A
    participant Auth as JWT Security
    participant Hub as WS_HUB

    User->>Client: Connect to /ws
    Client->>A: WebSocket Handshake + JWT
    A->>Auth: Validate JWT
    Auth-->>A: Token Valid
    A-->>Client: WebSocket Connected
    Client->>A: Subscribe to 4266-R1
    A->>A: Validate Action and Resource
    A->>Hub: subscribe(resource_id, client)
    Hub-->>A: Subscription Registered
    A-->>Client: Subscription ACK
```

## 11. WebSocket Real-Time Loan Notification

```mermaid
sequenceDiagram
    actor User
    participant WS as WebSocket Client
    participant REST as REST Client
    participant A as Service A
    participant B as Service B
    participant Hub as WS_HUB

    WS->>A: Connect to /ws with JWT
    WS->>A: Subscribe to 4266-R1
    A->>Hub: Register Subscription
    A-->>WS: ACK

    User->>REST: Create Loan
    REST->>A: POST /loans + JWT
    A->>A: Authenticate and Validate
    A->>B: gRPC ReserveCapacity
    B-->>A: Reservation Successful
    A->>A: Create Loan
    A->>Hub: Publish LOAN_CREATED
    Hub-->>WS: Push LOAN_CREATED Event
    A-->>REST: HTTP 201 Created
    WS-->>User: Display Real-Time Event
```

## 12. WebSocket Hub Responsibilities

```mermaid
flowchart TD
    Client["WebSocket Client"]
    Hub["WS_HUB"]
    Subscribe["subscribe()"]
    Publish["publish()"]
    Unsubscribe["unsubscribe_all()"]
    Mapping["Resource to Connected Clients"]

    Client --> Subscribe
    Subscribe --> Mapping
    Hub --> Publish
    Publish --> Mapping
    Mapping -->|"Send Event"| Client
    Client -->|"Disconnect"| Unsubscribe
    Unsubscribe --> Mapping
```

## 13. API Error Scenarios

```mermaid
flowchart TD
    Request["Client Sends Request"]
    Auth{"JWT Valid?"}
    Permission{"Permission Granted?"}
    Body{"Request Body Valid?"}
    ServiceB{"Service B Available?"}
    Operation["Execute Operation"]

    E401["401 Unauthorized"]
    E403["403 Forbidden"]
    E422["422 Validation Error"]
    E503["503 Service Unavailable"]
    Success["Successful Response"]

    Request --> Auth
    Auth -->|"No"| E401
    Auth -->|"Yes"| Permission
    Permission -->|"No"| E403
    Permission -->|"Yes"| Body
    Body -->|"No"| E422
    Body -->|"Yes"| ServiceB
    ServiceB -->|"No"| E503
    ServiceB -->|"Yes"| Operation
    Operation --> Success
```

## 14. Overall Loan Creation Sequence

```mermaid
sequenceDiagram
    actor User
    participant REST as REST Client
    participant A as Service A
    participant B as Service B
    participant Hub as WS_HUB
    participant WS as WebSocket Subscriber

    WS->>A: Connect and Authenticate
    WS->>A: Subscribe to Resource
    A->>Hub: Register Client
    A-->>WS: ACK

    User->>REST: Create Loan
    REST->>A: POST /loans
    A->>A: Verify JWT and Permissions
    A->>B: ReserveCapacity (gRPC)
    B-->>A: Capacity Reserved
    A->>A: Create Loan Record
    A->>Hub: Publish LOAN_CREATED
    Hub-->>WS: Push Event
    A-->>REST: HTTP 201 Created
    REST-->>User: Loan Details
    WS-->>User: Real-Time Notification
```

## 15. Communication Protocols

| Communication | Protocol | Data Format |
|---|---|---|
| Swagger to Service A | REST / HTTP | JSON |
| SOAP Client to Service A | SOAP / HTTP | XML |
| WebSocket Client to Service A | WebSocket | JSON Messages |
| Service A to Service B | gRPC | Protocol Buffers |
| Developer to Service A | Port Forward | TCP |

## 16. Main Components

| Component | Responsibility |
|---|---|
| Service A | Loan management, APIs, security, WebSocket events |
| Service B | Resource availability and capacity management |
| Kubernetes | Deploys and connects services |
| JWT | Authentication and user claims |
| WS_HUB | Manages subscriptions and publishes events |
| Swagger UI | Tests REST endpoints |
| SOAP Client | Sends XML-based SOAP requests |
| WebSocket Client | Receives real-time notifications |


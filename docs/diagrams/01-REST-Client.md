# Scenario 1 — REST Client (Swagger UI)

**Client type:** Swagger UI / HTTP Client  
**Protocol:** REST over HTTP  
**Data format:** JSON  
**Target:** Service A — Loan Service

## 1. REST Architecture

```mermaid
flowchart TB
    User["User"]
    Swagger["Swagger UI"]
    subgraph K8S["Kubernetes Cluster"]
        A["Service A — FastAPI"]
        Auth["JWT Authentication"]
        Loan["Loan Business Logic"]
        B["Service B — gRPC"]
    end
    User --> Swagger
    Swagger -->|"HTTP + JSON + JWT"| A
    A --> Auth
    Auth --> Loan
    Loan -->|"gRPC"| B
    B --> Loan
    Loan --> A
    A --> Swagger
```

## 2. Create Loan — Sequence

```mermaid
sequenceDiagram
    actor User
    participant Swagger as Swagger UI
    participant A as Service A
    participant Auth as JWT Security
    participant B as Service B

    User->>Swagger: POST /loans
    Swagger->>A: HTTP Request + Bearer JWT
    A->>Auth: Verify JWT
    Auth-->>A: Token Valid
    A->>Auth: Check Permissions
    Auth-->>A: Permission Granted
    A->>A: Validate Request
    A->>B: ReserveCapacity (gRPC)
    B->>B: Check and Reserve Capacity
    B-->>A: Reservation Result
    A->>A: Create Loan
    A-->>Swagger: HTTP 201 + JSON
    Swagger-->>User: Display Result
```

## 3. Authentication vs Authorization

```mermaid
flowchart TD
    Request["Incoming HTTP Request"]
    Token["Extract Bearer JWT"]
    Verify{"JWT Valid?"}
    Role{"Permission Allowed?"}
    E401["401 Unauthorized"]
    E403["403 Forbidden"]
    Continue["Continue Operation"]

    Request --> Token --> Verify
    Verify -->|"No"| E401
    Verify -->|"Yes"| Role
    Role -->|"No"| E403
    Role -->|"Yes"| Continue
```

## 4. User and Admin Roles

```mermaid
flowchart TD
    Request["Authenticated Request"]
    Role{"JWT Role"}
    User["User Role"]
    Admin["Admin Role"]
    Normal["Allowed User Operations"]
    Restricted["Admin-Only Operations"]
    Denied["403 Forbidden"]

    Request --> Role
    Role -->|"user"| User
    Role -->|"admin"| Admin
    User --> Normal
    User -->|"Admin-only endpoint"| Denied
    Admin --> Restricted
```

## 5. REST to gRPC

```mermaid
sequenceDiagram
    participant Client as Swagger
    participant A as Service A
    participant B as Service B

    Client->>A: REST Request
    A->>A: Authenticate and Validate
    A->>B: gRPC ReserveCapacity
    B-->>A: Reservation Result
    A->>A: Create Loan Record
    A-->>Client: HTTP Response
```

## 6. Capacity Reservation

```mermaid
flowchart TD
    Request["Create Loan"]
    Check["Validate Borrower and Quantity"]
    Limit{"Active Copy Limit Exceeded?"}
    Reserve["ReserveCapacity"]
    Capacity{"Enough Capacity?"}
    Create["Create Loan"]
    Reject["Reject Request"]
    Response["Return Response"]

    Request --> Check --> Limit
    Limit -->|"Yes"| Reject
    Limit -->|"No"| Reserve
    Reserve --> Capacity
    Capacity -->|"No"| Reject
    Capacity -->|"Yes"| Create
    Create --> Response
    Reject --> Response
```

## 7. REST Error Scenarios

```mermaid
flowchart TD
    Request["HTTP Request"]
    JWT{"JWT Valid?"}
    Permission{"Permission Granted?"}
    Body{"Body Valid?"}
    Service{"Service B Available?"}
    Success["Successful Operation"]
    E401["401 Unauthorized"]
    E403["403 Forbidden"]
    E422["422 Validation Error"]
    E503["503 Service Unavailable"]

    Request --> JWT
    JWT -->|"No"| E401
    JWT -->|"Yes"| Permission
    Permission -->|"No"| E403
    Permission -->|"Yes"| Body
    Body -->|"No"| E422
    Body -->|"Yes"| Service
    Service -->|"No"| E503
    Service -->|"Yes"| Success
```

## 8. Loan Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Active: Loan Created
    Active --> Cancelled: Cancel Loan
    Active --> Returned: Return Loan
    Cancelled --> [*]
    Returned --> [*]
```

## 9. REST Client Summary

- Swagger is an HTTP client used to test the REST API.
- Service A handles authentication, authorization, and loan logic.
- Service A communicates with Service B through gRPC.
- Successful loan creation returns HTTP 201.
- Authentication failure returns 401; permission failure returns 403.

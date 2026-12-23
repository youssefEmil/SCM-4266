# Scenario 3 — WebSocket Client

**Client type:** WebSocket Client  
**Protocol:** WebSocket  
**Data format:** JSON Messages  
**Target:** Service A — /ws

## 1. WebSocket Architecture

```mermaid
flowchart TB
    User["User"]
    Client["WebSocket Client"]
    subgraph A["Service A — FastAPI"]
        Endpoint["/ws Endpoint"]
        Auth["JWT Validation"]
        Hub["WS_HUB"]
    end
    REST["REST Loan Operation"]
    B["Service B — gRPC"]

    User --> Client
    Client <-->|"Persistent WebSocket Connection"| Endpoint
    Endpoint --> Auth
    Endpoint --> Hub
    REST --> A
    A -->|"ReserveCapacity"| B
    A -->|"Publish Event"| Hub
    Hub -->|"Push Notification"| Client
```

## 2. Connection and Authentication

```mermaid
sequenceDiagram
    participant Client as WebSocket Client
    participant A as Service A
    participant Auth as JWT Security

    Client->>A: Connect to /ws with JWT
    A->>Auth: Validate Token
    Auth-->>A: Token Valid
    A-->>Client: WebSocket Connected

    Note over Client,A: Invalid or missing JWT prevents a valid connection.
```

## 3. Subscription Flow

```mermaid
sequenceDiagram
    participant Client as WebSocket Client
    participant A as Service A
    participant Hub as WS_HUB

    Client->>A: subscribe — resource_id 4266-R1
    A->>A: Validate Action and Resource
    A->>Hub: subscribe(resource_id, client)
    Hub->>Hub: Register Client
    Hub-->>A: Subscription Registered
    A-->>Client: ACK — Subscribed Successfully
```

## 4. Real-Time Loan Notification

```mermaid
sequenceDiagram
    actor User
    participant WS as WebSocket Client
    participant REST as REST Client
    participant A as Service A
    participant B as Service B
    participant Hub as WS_HUB

    WS->>A: Connect with JWT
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
    Hub-->>WS: Push Event
    A-->>REST: HTTP 201 Created
    WS-->>User: Display Real-Time Event
```

## 5. WS_HUB Responsibilities

```mermaid
flowchart TD
    Client["WebSocket Client"]
    Hub["WS_HUB"]
    Subscribe["subscribe()"]
    Publish["publish()"]
    Unsubscribe["unsubscribe_all()"]
    Mapping["Resource ID → Connected Clients"]

    Client --> Subscribe
    Subscribe --> Mapping
    Hub --> Publish
    Publish --> Mapping
    Mapping -->|"Send Event"| Client
    Client -->|"Disconnect"| Unsubscribe
    Unsubscribe --> Mapping
```

## 6. WebSocket Connection Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Disconnected
    Disconnected --> Connecting: Handshake
    Connecting --> Connected: Valid JWT
    Connecting --> Disconnected: Invalid JWT
    Connected --> Subscribed: Subscribe Resource
    Subscribed --> Subscribed: Receive Event
    Subscribed --> Disconnected: Disconnect
    Connected --> Disconnected: Disconnect
```

## 7. Event Publishing

```mermaid
flowchart TD
    Loan["Successful Loan Operation"]
    Event["Build LOAN_CREATED Event"]
    Publish["WS_HUB.publish()"]
    Find["Find Subscribers for Resource"]
    Send["Send Event to Connected Clients"]
    Client["WebSocket Client Receives Event"]

    Loan --> Event --> Publish --> Find --> Send --> Client
```

## 8. WebSocket Summary

- WebSocket provides a persistent, bidirectional connection.
- The client authenticates using a JWT.
- The client subscribes to a resource.
- WS_HUB is an internal component inside Service A, not a separate microservice.
- REST loan creation triggers WS_HUB.publish().
- Subscribers receive LOAN_CREATED without polling.
- Disconnecting clients are unsubscribed.

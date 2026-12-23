# Scenario 2 — SOAP Client

**Client type:** SOAP Client / XML Client  
**Protocol:** SOAP over HTTP  
**Data format:** XML  
**Target:** Service A — SOAP Endpoint

## 1. SOAP Architecture

```mermaid
flowchart LR
    User["User"]
    Client["SOAP Client"]
    A["Service A — SOAP Endpoint"]
    B["Service B — gRPC"]

    User --> Client
    Client -->|"SOAP XML"| A
    A -->|"gRPC GetAvailability"| B
    B --> A
    A -->|"SOAP XML Response"| Client
```

## 2. SOAP Message Structure

```mermaid
flowchart TD
    Envelope["SOAP Envelope"]
    Header["SOAP Header — Optional"]
    Body["SOAP Body"]
    Request["GetAvailabilityRequest"]
    Response["GetAvailabilityResponse"]
    Fault["SOAP Fault"]

    Envelope --> Header
    Envelope --> Body
    Body --> Request
    Body --> Response
    Body --> Fault
```

## 3. Successful SOAP Request

```mermaid
sequenceDiagram
    actor User
    participant Client as SOAP Client
    participant A as Service A
    participant B as Service B

    User->>Client: Request Availability
    Client->>A: POST /soap — XML Envelope
    A->>A: Parse SOAP XML
    A->>A: Read GetAvailabilityRequest
    A->>B: gRPC GetAvailability
    B->>B: Read Capacity
    B-->>A: Availability Result
    A->>A: Build SOAP Response
    A-->>Client: HTTP 200 + XML Response
    Client-->>User: Display Availability
```

## 4. WSDL Contract

```mermaid
flowchart TD
    WSDL["WSDL Document"]
    Types["Types"]
    Messages["Messages"]
    PortType["PortType / Operations"]
    Binding["Binding"]
    Service["Service Endpoint"]

    WSDL --> Types
    WSDL --> Messages
    WSDL --> PortType
    WSDL --> Binding
    WSDL --> Service
    Types --> Schema["XML Schema"]
    PortType --> Operation["GetAvailability"]
    Binding --> Protocol["SOAP over HTTP"]
    Service --> Endpoint["/soap"]
```

## 5. SOAP Fault — Invalid Resource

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

## 6. SOAP to gRPC Communication

```mermaid
flowchart LR
    XML["SOAP XML Request"]
    Parser["Service A SOAP Parser"]
    Logic["Availability Logic"]
    GRPC["gRPC GetAvailability"]
    B["Service B"]
    Result["Availability Result"]
    XMLResponse["SOAP XML Response"]

    XML --> Parser --> Logic --> GRPC --> B
    B --> Result --> Logic --> XMLResponse
```

## 7. SOAP Client Summary

- SOAP uses XML messages.
- Envelope is the outer SOAP wrapper.
- Header is optional; Body carries the operation.
- WSDL describes the service contract and endpoint.
- Service A translates the SOAP operation into a gRPC call.
- An invalid resource produces a SOAP Fault.

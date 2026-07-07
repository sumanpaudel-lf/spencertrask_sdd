- Notifcation System
    - name : notification-system
    - overview : 3-5 liner
    - functional-requirement
        - what is must do technically
        - No Side effect to another component architecture
    - non-functional-requirement
        - scaling
        - security
        - reliability
    - product-context (complete requirement bounding)
        - venture onboarding
        - 
    - diagram : mermaid diagram
    - architecture : 
        - notification-queue (sqs) (entry point)
        - notification-async-trigger (event bridge)
        - notification-orchestrator (ecs service)
        - notification-sender (lambda)
    - api-contract : (how other services interact with this service)
        - event-type :
        - message : 
        - message-destination
    - multitenancy-model
        - 
    - code-interface-contract (what to do)
        - cross model referencing
        - interfaces
        - types

    - imlementation details (how to do)
    -logging-pattern
        - default pattern - tenantid, x-trace-id, service name, (restric logging of PII/PHI info,m data sanitization)
        - info logs 
        - warn
        - error
    - project-folder-structure
        - 

    - deployment-steps (cross file referencing)

    - error-handling-retries



     








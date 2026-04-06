# Authenticated Multi-User IT Assistant API - Phase 1

## Goal / Objective

Build a production-ready FastAPI backend service that provides authenticated IT support through AI-powered ticket management. Users can create, continue, and manage IT tickets with automated AI responses, escalation logic, and complete conversation history persistence.

## Scope

### In Scope
- [ ] JWT-based user authentication system
- [ ] Multi-user ticket management with ownership controls
- [ ] AI-powered IT troubleshooting responses via Ollama
- [ ] Conversation history persistence per ticket
- [ ] Automatic escalation after max AI attempts or timeout
- [ ] Manual escalation on user request
- [ ] Ticket lifecycle management (open, in-progress, escalated, closed)
- [ ] MongoDB persistence with proper indexing
- [ ] Production deployment configuration (Nginx + Gunicorn)
- [ ] Input validation and error handling
- [ ] Logging and observability

### Out of Scope
- HR/Admin assistant capabilities (future phase)
- Human agent queue interface (future phase)  
- Real-time notifications/WebSocket support
- File upload/attachment support
- Ticket assignment to specific agents
- Advanced reporting/analytics
- Multi-tenant organization support

## Architecture Overview

```
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌──────────────┐
│   Nginx     │───▶│   Gunicorn   │───▶│   FastAPI   │───▶│   MongoDB    │
│ (Proxy/LB)  │    │(WSGI Server) │    │   Backend   │    │  (Persistence)│
└─────────────┘    └──────────────┘    └─────┬───────┘    └──────────────┘
                                              │
                                              ▼
                                        ┌─────────────┐
                                        │   Ollama    │
                                        │ (Local LLM) │
                                        └─────────────┘
```

**Flow**: Client → Nginx → Gunicorn → FastAPI → {MongoDB, Ollama} → Response chain

## Module Breakdown

```
app/
├── main.py              # FastAPI app initialization
├── config.py            # Configuration management
├── dependencies.py      # Shared dependencies (auth, db)
├── auth/
│   ├── __init__.py
│   ├── models.py        # User Pydantic models
│   ├── router.py        # Auth endpoints (/login, /register)
│   ├── service.py       # Auth business logic
│   └── utils.py         # JWT utilities, password hashing
├── tickets/
│   ├── __init__.py
│   ├── models.py        # Ticket Pydantic models
│   ├── router.py        # Ticket endpoints
│   ├── service.py       # Ticket business logic
│   └── exceptions.py    # Custom exceptions
├── ai/
│   ├── __init__.py
│   ├── client.py        # Ollama client wrapper
│   ├── prompts.py       # IT troubleshooting prompts
│   └── service.py       # AI orchestration logic
├── database/
│   ├── __init__.py
│   ├── connection.py    # MongoDB connection
│   └── repositories.py  # Data access layer
├── utils/
│   ├── __init__.py
│   ├── logging.py       # Structured logging
│   └── validators.py    # Custom validation logic
└── tests/
    ├── conftest.py
    ├── test_auth.py
    ├── test_tickets.py
    └── test_ai.py
```

## Folder Structure

```
supervisor_it_assistant/
├── app/                 # Application source code
├── nginx/               # Nginx configuration
│   └── default.conf
├── scripts/             # Deployment scripts
│   ├── start.sh
│   └── health_check.sh
├── requirements.txt     # Python dependencies
├── pyproject.toml       # Poetry/build configuration
├── docker-compose.yml   # Local development
├── Dockerfile           # Container definition
├── .env.example         # Environment variables template
├── gunicorn_config.py   # Gunicorn configuration
└── README.md           # Setup instructions
```

## Database Design

### Collections

#### users
```javascript
{
  "_id": ObjectId,
  "username": "string",           // unique
  "email": "string",              // unique
  "password_hash": "string",      // bcrypt
  "full_name": "string",
  "role": "user",                 // enum: user, admin
  "created_at": ISODate,
  "updated_at": ISODate,
  "is_active": true
}
```

#### tickets
```javascript
{
  "_id": ObjectId,
  "ticket_id": "string",          // unique, format: IT-YYYYMMDD-XXXX
  "user_id": ObjectId,            // foreign key to users
  "title": "string",
  "description": "string",
  "status": "open",               // enum: open, in_progress, escalated, closed
  "priority": "medium",           // enum: low, medium, high, urgent
  "category": "hardware",         // enum: hardware, software, network, access
  "ai_attempts": 0,               // counter for AI responses
  "max_ai_attempts": 3,          // configurable limit
  "escalated_at": null,          // ISODate when escalated
  "escalated_by": null,          // enum: ai_max_attempts, ai_timeout, user_request
  "closed_at": null,             // ISODate when closed
  "created_at": ISODate,
  "updated_at": ISODate,
  "metadata": {
    "user_agent": "string",
    "ip_address": "string"
  }
}
```

#### conversations
```javascript
{
  "_id": ObjectId,
  "ticket_id": ObjectId,         // foreign key to tickets
  "messages": [
    {
      "id": "string",            // uuid
      "role": "user",            // enum: user, assistant, system
      "content": "string",
      "timestamp": ISODate,
      "ai_model": null,          // string if role=assistant
      "response_time_ms": null   // int if role=assistant
    }
  ],
  "created_at": ISODate,
  "updated_at": ISODate
}
```

### Indexes

```javascript
// users collection
db.users.createIndex({ "username": 1 }, { unique: true })
db.users.createIndex({ "email": 1 }, { unique: true })

// tickets collection  
db.tickets.createIndex({ "ticket_id": 1 }, { unique: true })
db.tickets.createIndex({ "user_id": 1 })
db.tickets.createIndex({ "status": 1 })
db.tickets.createIndex({ "created_at": -1 })
db.tickets.createIndex({ "user_id": 1, "status": 1 })

// conversations collection
db.conversations.createIndex({ "ticket_id": 1 }, { unique: true })
```

## API Design

### Authentication Endpoints

#### POST /auth/register
```json
// Request
{
  "username": "john_doe",
  "email": "john@company.com", 
  "password": "SecurePass123!",
  "full_name": "John Doe"
}

// Response (201)
{
  "user_id": "507f1f77bcf86cd799439011",
  "username": "john_doe",
  "message": "User registered successfully"
}

// Response (400)
{
  "detail": "Username already exists"
}
```

#### POST /auth/login
```json
// Request
{
  "username": "john_doe",
  "password": "SecurePass123!"
}

// Response (200)
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "507f1f77bcf86cd799439011",
    "username": "john_doe",
    "full_name": "John Doe",
    "role": "user"
  }
}

// Response (401)
{
  "detail": "Invalid credentials"
}
```

### Ticket Management Endpoints

#### POST /tickets
```json
// Request
{
  "title": "Laptop won't start after Windows update",
  "description": "My laptop shows a blue screen after the latest Windows update. Error code: 0x000000EF",
  "category": "hardware",
  "priority": "high"
}

// Response (201)
{
  "ticket_id": "IT-20261206-0001",
  "title": "Laptop won't start after Windows update",
  "status": "open",
  "created_at": "2026-12-06T10:30:00Z",
  "ai_response": {
    "content": "I'll help you resolve this blue screen error...",
    "response_time_ms": 1250
  }
}
```

#### GET /tickets
```json
// Query params: ?status=open&limit=20&offset=0

// Response (200)
{
  "tickets": [
    {
      "ticket_id": "IT-20261206-0001",
      "title": "Laptop won't start after Windows update",
      "status": "open",
      "priority": "high",
      "ai_attempts": 1,
      "created_at": "2026-12-06T10:30:00Z",
      "updated_at": "2026-12-06T10:30:15Z"
    }
  ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

#### GET /tickets/{ticket_id}
```json
// Response (200)
{
  "ticket_id": "IT-20261206-0001",
  "title": "Laptop won't start after Windows update", 
  "description": "My laptop shows a blue screen...",
  "status": "open",
  "priority": "high",
  "category": "hardware",
  "ai_attempts": 1,
  "max_ai_attempts": 3,
  "created_at": "2026-12-06T10:30:00Z",
  "conversation": [
    {
      "id": "msg-001",
      "role": "user",
      "content": "My laptop shows a blue screen after the latest Windows update. Error code: 0x000000EF",
      "timestamp": "2026-12-06T10:30:00Z"
    },
    {
      "id": "msg-002", 
      "role": "assistant",
      "content": "I'll help you resolve this blue screen error...",
      "timestamp": "2026-12-06T10:30:15Z",
      "ai_model": "llama2:13b",
      "response_time_ms": 1250
    }
  ]
}

// Response (404)
{
  "detail": "Ticket not found"
}

// Response (403)
{
  "detail": "Access denied: ticket belongs to another user"
}
```

#### POST /tickets/{ticket_id}/messages
```json
// Request
{
  "content": "I tried the safe mode but still getting the same error"
}

// Response (200)
{
  "message_id": "msg-003",
  "ai_response": {
    "content": "Since safe mode didn't work, let's try...",
    "response_time_ms": 980
  },
  "ticket_status": "in_progress",
  "ai_attempts": 2
}

// Response (400) - Max attempts reached
{
  "detail": "Maximum AI attempts reached. Ticket escalated to human support.",
  "ticket_status": "escalated",
  "escalated_by": "ai_max_attempts"
}
```

#### POST /tickets/{ticket_id}/escalate
```json
// Request
{
  "reason": "I need to speak with a human agent"
}

// Response (200)
{
  "message": "Ticket escalated to human support",
  "ticket_status": "escalated",
  "escalated_by": "user_request",
  "escalated_at": "2026-12-06T11:45:00Z"
}
```

#### PATCH /tickets/{ticket_id}/close
```json
// Response (200)
{
  "message": "Ticket closed successfully",
  "ticket_status": "closed",
  "closed_at": "2026-12-06T12:00:00Z"
}

// Response (400)
{
  "detail": "Cannot close ticket that is already closed"
}
```

### Validation Rules

- **Username**: 3-50 chars, alphanumeric + underscore only
- **Email**: Valid email format, max 254 chars
- **Password**: Min 8 chars, must contain uppercase, lowercase, number, special char
- **Ticket title**: 1-200 chars, required
- **Ticket description**: 1-2000 chars, required  
- **Message content**: 1-1000 chars, required
- **Category**: Must be one of: hardware, software, network, access
- **Priority**: Must be one of: low, medium, high, urgent

## Authentication Flow

```
1. User registers/logs in
   ↓
2. Server validates credentials
   ↓
3. Server generates JWT with user_id, role, expiration
   ↓
4. Client stores token, includes in Authorization header
   ↓
5. Server validates JWT on protected endpoints
   ↓
6. Server extracts user context from token
```

**JWT Payload**:
```json
{
  "sub": "507f1f77bcf86cd799439011",  // user_id
  "username": "john_doe",
  "role": "user",
  "iat": 1733486400,                  // issued at
  "exp": 1733490000                   // expires at (1 hour)
}
```

## Ticket Lifecycle

```
[CREATE] → open → in_progress → {escalated, closed}
                      ↓
                 (AI attempts)
                      ↓
                {max_attempts} → escalated
                      ↓
                 {user_request} → escalated
                      ↓
                 {ai_timeout} → escalated
                      ↓
                {user_closes} → closed
```

**Status Transitions**:
- `open` → `in_progress`: First AI response generated
- `in_progress` → `escalated`: Max AI attempts OR user request OR AI timeout
- `in_progress` → `closed`: User closes ticket
- `escalated` → `closed`: User closes ticket (human resolution complete)

## AI Orchestration Logic

### Retry Policy
```python
MAX_AI_ATTEMPTS = 3
AI_TIMEOUT_SECONDS = 30
RETRY_BACKOFF = [1, 2, 5]  # seconds between retries
```

### Timeout Policy
- Single AI request timeout: 30 seconds
- 3 retry attempts with exponential backoff
- After timeout → escalate with reason: `ai_timeout`

### Escalation Policy
```python
def should_escalate(ticket, ai_attempts):
    if ai_attempts >= MAX_AI_ATTEMPTS:
        return True, "ai_max_attempts"
    
    if ai_request_timed_out:
        return True, "ai_timeout" 
        
    if user_requested_escalation:
        return True, "user_request"
        
    return False, None
```

## Business Rules

### User Access Control
- Users can only access their own tickets
- No cross-user ticket visibility
- Admin role reserved for future phases

### Ticket Creation
- Every ticket must have title + description
- Default priority: `medium`
- Default category: `software`
- Auto-generate ticket_id: `IT-YYYYMMDD-XXXX`

### AI Response Rules
- AI responds immediately on ticket creation
- AI responds when user adds new message
- AI does not respond if ticket is escalated or closed
- Track response time for observability

### Escalation Rules
- Automatic escalation after 3 AI attempts
- Manual escalation allowed at any time
- Once escalated, no more AI responses
- Escalated tickets require human intervention

### Closure Rules
- Users can close their own tickets anytime
- Closed tickets cannot receive new messages
- Closed tickets cannot be reopened (create new ticket)

## Edge Cases

### Authentication Edge Cases
- [ ] Invalid/expired JWT token → 401 Unauthorized
- [ ] Malformed JWT token → 401 Unauthorized  
- [ ] User account deactivated → 401 Unauthorized
- [ ] Username/email already exists → 400 Bad Request
- [ ] Weak password validation → 400 Bad Request

### Ticket Access Edge Cases
- [ ] User tries to access another user's ticket → 403 Forbidden
- [ ] Non-existent ticket_id → 404 Not Found
- [ ] Invalid ticket_id format → 400 Bad Request
- [ ] Attempt to modify closed ticket → 400 Bad Request

### AI Processing Edge Cases
- [ ] Ollama service unavailable → escalate with `ai_timeout`
- [ ] AI response exceeds timeout → escalate with `ai_timeout`
- [ ] Malformed AI response → retry with different prompt
- [ ] Empty AI response → retry with error context
- [ ] AI service returns error → escalate after retries

### Message Handling Edge Cases
- [ ] Empty message content → 400 Bad Request
- [ ] Message too long (>1000 chars) → 400 Bad Request
- [ ] Duplicate message submission → return existing response
- [ ] Message to escalated ticket → 400 Bad Request
- [ ] Message to closed ticket → 400 Bad Request

### Database Edge Cases
- [ ] MongoDB connection lost → retry with circuit breaker
- [ ] Duplicate ticket_id generation → retry with new ID
- [ ] Concurrent ticket updates → optimistic locking
- [ ] Database transaction failure → rollback and retry

## Security Considerations

### Authentication Security
- [ ] Passwords hashed with bcrypt (min 12 rounds)
- [ ] JWT signed with strong secret (min 256-bit)
- [ ] Token expiration enforced (1 hour default)
- [ ] No sensitive data in JWT payload
- [ ] Rate limiting on auth endpoints

### Input Validation
- [ ] All inputs sanitized and validated
- [ ] SQL injection prevention (parameterized queries)
- [ ] XSS prevention (input encoding)
- [ ] CSRF protection for state-changing operations
- [ ] File upload validation (future feature)

### Access Control
- [ ] Ticket ownership verification on all operations
- [ ] Admin endpoints protected with role checks
- [ ] API rate limiting per user/IP
- [ ] Request size limits enforced
- [ ] Error details don't leak sensitive information

### Data Protection
- [ ] Sensitive data encrypted at rest
- [ ] TLS 1.3 enforced for all communications
- [ ] Database credentials in environment variables
- [ ] API keys/secrets not in source code
- [ ] Audit logging for sensitive operations

## Logging and Observability

### Structured Logging
```python
{
  "timestamp": "2026-12-06T10:30:00Z",
  "level": "INFO",
  "service": "it-assistant-api",
  "event": "ticket_created",
  "user_id": "507f1f77bcf86cd799439011",
  "ticket_id": "IT-20261206-0001",
  "duration_ms": 150,
  "metadata": {
    "category": "hardware",
    "priority": "high"
  }
}
```

### Key Events to Log
- [ ] User authentication (success/failure)
- [ ] Ticket creation/updates
- [ ] AI request/response cycles
- [ ] Escalation events
- [ ] API errors and exceptions
- [ ] Performance metrics (response times)
- [ ] Database connection issues

### Monitoring Endpoints
- [ ] `GET /health` - Service health check
- [ ] `GET /metrics` - Prometheus metrics
- [ ] `GET /version` - Build information

### Alerting Criteria
- [ ] High error rates (>5% in 5 minutes)
- [ ] Slow response times (>2s average)
- [ ] Database connection failures
- [ ] AI service unavailability
- [ ] Memory/CPU usage thresholds

## Implementation Plan

### Phase 1: Core Infrastructure (Week 1)
- [ ] Set up FastAPI project structure
- [ ] Configure MongoDB connection and models
- [ ] Implement basic health check endpoints
- [ ] Set up logging and error handling
- [ ] Create development Docker environment

### Phase 2: Authentication System (Week 1)
- [ ] Implement user registration/login
- [ ] JWT token generation and validation
- [ ] Password hashing and validation
- [ ] Auth middleware and dependencies
- [ ] Basic user CRUD operations

### Phase 3: Ticket Management (Week 2)  
- [ ] Ticket creation and retrieval endpoints
- [ ] Ownership-based access control
- [ ] Ticket status transitions
- [ ] Message history management
- [ ] Input validation and error handling

### Phase 4: AI Integration (Week 2)
- [ ] Ollama client integration
- [ ] IT troubleshooting prompt engineering
- [ ] AI response generation and storage
- [ ] Timeout and retry logic
- [ ] Escalation handling

### Phase 5: Production Setup (Week 3)
- [ ] Gunicorn configuration
- [ ] Nginx reverse proxy setup
- [ ] Environment variable management
- [ ] Database indexing optimization
- [ ] Security hardening

### Phase 6: Testing & Deployment (Week 3)
- [ ] Unit tests for all modules
- [ ] Integration tests for API endpoints
- [ ] Load testing with realistic data
- [ ] Production deployment scripts
- [ ] Monitoring and alerting setup

## Developer Task Checklist

### Environment Setup
- [ ] Clone repository and set up virtual environment
- [ ] Install requirements: `pip install -r requirements.txt`
- [ ] Set up MongoDB locally or connection string
- [ ] Install and configure Ollama with IT model
- [ ] Copy `.env.example` to `.env` and configure
- [ ] Run database migrations/setup scripts

### Authentication Module
- [ ] Create `User` Pydantic model with validation
- [ ] Implement password hashing utilities
- [ ] Build JWT token generation/validation
- [ ] Create registration endpoint with validation
- [ ] Create login endpoint with error handling
- [ ] Write auth middleware for protected routes
- [ ] Add rate limiting to auth endpoints
- [ ] Write unit tests for auth logic

### Database Layer
- [ ] Set up MongoDB connection with retry logic
- [ ] Create collections and indexes
- [ ] Implement user repository with CRUD operations
- [ ] Implement ticket repository with queries
- [ ] Implement conversation repository
- [ ] Add connection pooling and health checks
- [ ] Write database integration tests

### Ticket Management
- [ ] Create ticket Pydantic models
- [ ] Implement ticket creation endpoint
- [ ] Implement ticket retrieval (list/detail)
- [ ] Add ownership verification middleware
- [ ] Implement message posting endpoint
- [ ] Add ticket status transition logic
- [ ] Implement escalation endpoint
- [ ] Implement ticket closure endpoint
- [ ] Add input validation and sanitization
- [ ] Write comprehensive API tests

### AI Integration  
- [ ] Set up Ollama client with timeout handling
- [ ] Design IT troubleshooting prompts
- [ ] Implement AI response generation
- [ ] Add retry logic with exponential backoff
- [ ] Implement escalation triggers
- [ ] Add response time tracking
- [ ] Handle AI service errors gracefully
- [ ] Write AI integration tests

### Production Configuration
- [ ] Configure Gunicorn with optimal worker settings
- [ ] Set up Nginx configuration with SSL
- [ ] Implement health check endpoints
- [ ] Configure structured logging
- [ ] Add Prometheus metrics endpoint
- [ ] Set up environment variable validation
- [ ] Create deployment scripts
- [ ] Write production documentation

## Acceptance Criteria

### Functional Requirements
- [ ] Users can register with unique username/email
- [ ] Users can authenticate and receive valid JWT token
- [ ] Users can create tickets with title/description
- [ ] AI responds automatically to new tickets within 30s
- [ ] Users can continue conversations with follow-up messages
- [ ] Tickets escalate automatically after 3 AI attempts
- [ ] Users can manually escalate tickets at any time
- [ ] Users can close their own tickets
- [ ] Users can only access their own tickets
- [ ] Conversation history is preserved per ticket

### Non-Functional Requirements
- [ ] API response time <500ms for 95% of requests
- [ ] System handles 100 concurrent users
- [ ] 99.9% uptime during business hours
- [ ] All passwords properly hashed and secured
- [ ] JWT tokens expire and are properly validated
- [ ] Database queries are optimized with indexes
- [ ] Error messages don't expose sensitive information
- [ ] All inputs are validated and sanitized

### Security Requirements
- [ ] Authentication required for all ticket operations
- [ ] Cross-user access prevention enforced
- [ ] Rate limiting prevents abuse
- [ ] TLS encryption for all API communications
- [ ] Sensitive configuration in environment variables
- [ ] Audit logging for security events
- [ ] Error handling doesn't leak system information

## Manual Testing Scenarios

### Happy Path Testing
1. **User Registration & Login**
   ```bash
   # Register new user
   curl -X POST http://localhost:8000/auth/register \
     -H "Content-Type: application/json" \
     -d '{"username":"testuser","email":"test@example.com","password":"SecurePass123!","full_name":"Test User"}'
   
   # Login with credentials  
   curl -X POST http://localhost:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username":"testuser","password":"SecurePass123!"}'
   ```

2. **Ticket Creation & AI Response**
   ```bash
   # Create ticket (use JWT from login)
   curl -X POST http://localhost:8000/tickets \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"title":"Printer not working","description":"My printer shows offline status","category":"hardware","priority":"medium"}'
   ```

3. **Continue Conversation**
   ```bash  
   # Add follow-up message
   curl -X POST http://localhost:8000/tickets/IT-20261206-0001/messages \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"content":"I tried restarting the printer but still offline"}'
   ```

### Error Path Testing
1. **Invalid Authentication**
   ```bash
   # Invalid credentials
   curl -X POST http://localhost:8000/auth/login \
     -H "Content-Type: application/json" \
     -d '{"username":"testuser","password":"wrongpassword"}'
   # Expected: 401 Unauthorized
   
   # Expired/invalid token
   curl -X GET http://localhost:8000/tickets \
     -H "Authorization: Bearer invalid_token"  
   # Expected: 401 Unauthorized
   ```

2. **Access Control Violations**
   ```bash
   # Try to access another user's ticket
   curl -X GET http://localhost:8000/tickets/IT-20261206-0002 \
     -H "Authorization: Bearer $USER1_TOKEN"
   # Expected: 403 Forbidden
   ```

3. **Input Validation Errors**
   ```bash
   # Empty ticket title
   curl -X POST http://localhost:8000/tickets \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"title":"","description":"Some issue"}'
   # Expected: 400 Bad Request
   
   # Message too long (>1000 chars)
   curl -X POST http://localhost:8000/tickets/IT-20261206-0001/messages \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"content":"'$(python -c 'print("a" * 1001)')'"}'
   # Expected: 400 Bad Request
   ```

### Edge Case Testing
1. **AI Service Failures**
   - Stop Ollama service and create ticket → should escalate
   - Set very low AI timeout → should escalate after timeout
   - Create ticket that reaches max attempts → should escalate

2. **Database Connection Issues**
   - Stop MongoDB during request → should return 503 Service Unavailable
   - Large payload that exceeds limits → should return 413 Payload Too Large

3. **Concurrent Operations**
   - Multiple users creating tickets simultaneously
   - User adding messages while AI is responding
   - Rapid successive message posts (rate limiting)

## Deployment Notes

### Nginx Configuration
```nginx
# /etc/nginx/sites-available/it-assistant
server {
    listen 80;
    server_name it-assistant.company.com;
    
    # Rate limiting
    limit_req_zone $binary_remote_addr zone=auth:10m rate=5r/m;
    limit_req_zone $binary_remote_addr zone=api:10m rate=100r/m;
    
    location /auth/ {
        limit_req zone=auth burst=5 nodelay;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    location / {
        limit_req zone=api burst=20 nodelay;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### Gunicorn Configuration
```python
# gunicorn_config.py
bind = "127.0.0.1:8000"
workers = 4  # 2 * CPU cores
worker_class = "uvicorn.workers.UvicornWorker"
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 50
timeout = 30
keepalive = 2
preload_app = True
```

### Environment Variables
```bash
# .env
DATABASE_URL=mongodb://localhost:27017/it_assistant
JWT_SECRET_KEY=your-super-secret-jwt-key-min-256-bits
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60

OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama2:13b
AI_TIMEOUT_SECONDS=30
MAX_AI_ATTEMPTS=3

LOG_LEVEL=INFO
ENVIRONMENT=production

# Security
ALLOWED_HOSTS=["it-assistant.company.com"]
CORS_ORIGINS=["https://company.com"]
API_RATE_LIMIT=100
AUTH_RATE_LIMIT=5
```

### Deployment Steps
1. **Server Setup**
   ```bash
   # Install dependencies
   sudo apt update && sudo apt install -y python3.11 python3-pip nginx mongodb
   
   # Install Ollama
   curl -fsSL https://ollama.com/install.sh | sh
   ollama pull llama2:13b
   ```

2. **Application Deployment** 
   ```bash
   # Create app user and directory
   sudo useradd -m -s /bin/bash itassistant
   sudo -u itassistant git clone <repo> /home/itassistant/app
   
   # Install Python dependencies
   cd /home/itassistant/app
   python3 -m venv venv  
   source venv/bin/activate
   pip install -r requirements.txt
   
   # Set up environment
   cp .env.example .env
   # Edit .env with production values
   
   # Create systemd service
   sudo cp deploy/it-assistant.service /etc/systemd/system/
   sudo systemctl enable it-assistant
   sudo systemctl start it-assistant
   ```

3. **Database Setup**
   ```bash
   # Create MongoDB indexes
   python scripts/create_indexes.py
   
   # Verify connection
   python scripts/health_check.py
   ```

### Health Checks
```bash
# Application health
curl http://localhost:8000/health

# Database connectivity  
curl http://localhost:8000/health/db

# AI service connectivity
curl http://localhost:8000/health/ai
```

## Future Enhancements

### Phase 2: Human Agent Queue
- Agent dashboard for escalated tickets
- Ticket assignment and routing
- Agent workload balancing  
- Customer satisfaction ratings
- Response time SLA tracking

### Phase 3: Advanced Features  
- Inactivity timeout (auto-close stale tickets)
- Ticket summaries and knowledge extraction
- RAG-based knowledge base for AI responses
- File upload/attachment support
- Real-time notifications and WebSocket support

### Phase 4: HR/Admin Expansion
- HR assistant with different prompts/models  
- Admin assistant for system operations
- Department-specific routing
- Advanced role-based access control
- Multi-tenant organization support

### Phase 5: Analytics & Insights
- Ticket volume and trend analysis
- AI resolution rate metrics
- Common issue identification
- Performance dashboards
- Customer satisfaction tracking
- AI model fine-tuning based on feedback

### Phase 6: Integration & Automation
- LDAP/SSO integration for enterprise auth
- Integration with existing ticketing systems
- Automated ticket routing based on content
- Escalation to external systems (Slack, Teams)
- API webhooks for external integrations
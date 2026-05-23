# 🚀 ZeloraTech HR Automation

A production-grade **multi-agent HR automation engine** that intelligently routes requests, manages employee memories, and handles scheduling, leave, and compliance tasks.

---

### Open your browser
```
http://localhost:8000/
```

---

## 🛠️ Manual Setup (All Platforms)

### Prerequisites
- **Python** 3.11 or higher
- **pip** (latest version)

### Step-by-step

```bash
# 1. Clone the project
git clone <repo-url>
cd hr-automation

# 2. Create a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

# 4. Configure (optional - uses mock by default)
cp .env.example .env

# 5. Start the server
python -m uvicorn main:app --reload --port 8000
```

### Open the app
```
http://localhost:8000/
```

---

## 🎯 How It Works

```
Your Request
    ↓
┌─────────────────────────────────────────────────┐
│     Multi-Agent Orchestrator (LangGraph)        │
├─────────────────────────────────────────────────┤
│                                                 │
│  ✓ Retrieve employee memory                    │
│  ✓ Classify request intent                     │
│  ✓ Route to the right agent:                   │
│    • Scheduling Agent                          │
│    • Leave Agent                               │
│    • Compliance Agent                          │
│    • Clarification Agent                       │
│  ✓ Update memory & audit logs                  │
│                                                 │
└─────────────────────────────────────────────────┘
    ↓
Response Ready
```

---

## 📡 API Endpoints

### Submit a Request
```bash
POST /api/request

Example:
curl -X POST http://localhost:8000/api/request \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "emp_001",
    "message": "I need annual leave from June 10 to June 14.",
    "session_id": "session-abc"
  }'
```

### View Audit Log
```bash
GET /api/audit
```
See all processed requests and system actions.

### Check Employee Memory
```bash
GET /api/memory/{user_id}
```
View short-term and long-term memory for an employee.

### Add Memory Manually
```bash
POST /api/memory

Example:
curl -X POST http://localhost:8000/api/memory \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "emp_001",
    "event_type": "LEAVE",
    "summary": "Employee prefers morning meetings.",
    "significance": 0.80
  }'
```

### Clear Employee Memory
```bash
DELETE /api/memory/{user_id}
```

### Health Check
```bash
GET /api/health
```
Verify server and dependencies are running.

---

## ⚙️ Configuration

### Default (No API Key Needed)
By default, the system runs with **mock data** and deterministic responses. Perfect for testing!

**File:** `.env`
```env
USE_LLM=false
```

### With OpenRouter (Optional)
To use real AI responses with OpenRouter:

```env
USE_LLM=true
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=your_api_key_here
OPENROUTER_MODEL=nvidia/nemotron-3-super-120b-a12b:free
```

---

## 📁 Project Structure

```
hr-automation/
│
├── main.py                  ← App entry point
├── requirements.txt         ← Dependencies
├── .env.example            ← Config template
│
├── app/
│   ├── api/
│   │   └── routes.py       ← REST endpoints
│   │
│   ├── agents/             ← AI agents
│   │   ├── orchestrator.py      (Main router)
│   │   ├── scheduling_agent.py  (Handles schedules)
│   │   ├── leave_agent.py       (Handles time off)
│   │   ├── compliance_agent.py  (HR compliance)
│   │   └── clarification_agent.py (Asks for details)
│   │
│   ├── core/
│   │   ├── config.py            (Settings)
│   │   ├── llm_client.py        (AI provider adapter)
│   │   ├── intent_classifier.py (Request analyzer)
│   │   ├── audit.py             (Logging service)
│   │   └── mock_data.py         (Test data)
│   │
│   ├── database/
│   │   └── db.py           ← SQLite setup
│   │
│   ├── memory/
│   │   ├── stm.py          (Short-term memory)
│   │   ├── ltm.py          (Long-term memory)
│   │   └── memory_manager.py (Memory controller)
│   │
│   └── schemas/
│       └── models.py       ← Data models
│
└── tests/
    └── test_api.py         ← 17 unit tests
```

---

## 🔧 Features

✅ **Multi-Agent Routing** — Different requests go to the right agent  
✅ **Memory System** — Short-term & long-term employee memory  
✅ **Audit Logs** — Complete request & action history  
✅ **LLM Support** — Works with OpenRouter or Anthropic (optional)  
✅ **Mock Fallback** — Full functionality without an API key  
✅ **SQLite Database** — Persistent storage  
✅ **REST API** — Easy integration with any frontend  
✅ **Interactive Dashboard** — Built-in UI at localhost:8000  

---

## 🎓 Example Workflows

### 1. Employee requests leave
```
Request: "I need annual leave from June 10 to June 14."
↓
Intent: LEAVE_REQUEST
↓
Routed to: LeaveAgent
↓
Response: "Leave request recorded. HR will confirm within 24 hours."
↓
Memory updated: Employee's leave preferences stored
```

### 2. Check employee history
```bash
GET /api/memory/emp_001
```
Returns: All past requests, preferences, and notes about this employee.

### 3. View all actions taken
```bash
GET /api/audit
```
Returns: Complete log of every request processed and action taken.

---

## 🚀 Next Steps

- ✅ Start the server: `python -m uvicorn main:app --reload --port 8000`
- 📖 Open the dashboard: `http://localhost:8000/`
- 🧪 Try the test endpoints in the interactive Swagger UI
- 🔑 (Optional) Add your OpenRouter API key to enable real AI

---


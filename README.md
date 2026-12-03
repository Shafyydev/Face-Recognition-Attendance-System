# Face Recognition Attendance System

**A desktop and web student attendance management system powered by real-time face recognition, automated attendance tracking, multi-provider SMS alerts, and executive analytics reporting.**

[**View Source Code →**](https://github.com/Shafyydev/Face-Recognition-Attendance-System)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-3.0-000000?logo=flask&logoColor=white)
![OpenCV](https://img.shields.io/badge/OpenCV-4.8+-5C3EE8?logo=opencv&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-WAL-003B57?logo=sqlite&logoColor=white)
![NumPy](https://img.shields.io/badge/NumPy-1.26-013243?logo=numpy&logoColor=white)
![OpenPyXL](https://img.shields.io/badge/OpenPyXL-3.1+-217346?logo=microsoftexcel&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Overview

The **Face Recognition Attendance System** (configured for **St. Joseph's College of Arts & Science (Autonomous), Cuddalore**) automates daily campus attendance using live webcam facial recognition.

Built with Python, OpenCV, `face_recognition` (`dlib`), Flask, SQLAlchemy/SQLite, `openpyxl`, and `pywebview`, the system isolates heavy face-recognition inference in a dedicated background process while serving a dark-themed dashboard featuring an animated startup splash screen, live recognition overlays, voice feedback, time-cutoff rules, `.env`-synchronized admin authentication, automated SMS alerts, and HOD-ready analytics exports.

---

## Application Preview

![Face Recognition Attendance System Dashboard](face_recognition_attendance_system%20preview.png)

*Live camera stream with HUD recognition banners, animated splash screen, real-time statistics, department breakdowns, date-scoped activity logs, student management, and weekly/monthly/yearly analytics.*

---

## Key Features

### Real-Time Face Recognition & Camera Feedback
- **Multi-Process Recognition Worker** — Executes frame encoding and embedding matching in a dedicated child process (`face_utils/recognition_worker.py`) to keep video streaming and UI interactions responsive.
- **Multi-Frame Confirmation Engine** — Requires matches to pass maximum embedding distance (`0.50`), minimum identity margin (`0.08`), and 3 consecutive processed frames (`RecognitionDecisionEngine`) before committing attendance.
- **Status-Coded Overlays & HUD Banner** — Draws live bounding boxes (`Present`, `Confirming`, `(Already Present)`, `(Already Absent)`, `Absent`, and `No Attendance Today` on Sundays) paired with a live dashboard recognition HUD.
- **Text-to-Speech (TTS) Announcements** — Non-blocking daemon worker (`tts_service.py` via `pyttsx3`) speaks attendance status updates aloud without slowing down frame capture.

### Attendance Rules, Scheduling & Date Management
- **Automated Time Cutoffs**:
  - Before **8:30 AM** → `on_time`
  - **8:30 AM – 9:30 AM** → `late` (dispatches late-arrival SMS alerts)
  - After **9:30 AM** → `absent` (camera marks absent & dispatches absent SMS alerts)
- **Automated Daily Absentee Scheduler** — Background scheduler (`notification_service.py`) reconciles unmarked active students after the **9:30 AM** cutoff, records `absent` entries, sends alerts, and supports manual reconciliation via `POST /api/absentee/trigger`.
- **Sunday / Non-Working Day Protection** — Punches check-ins as `no_attendance`, disables manual overrides (`403`), and suppresses absentee runs and SMS notifications on Sundays.
- **Date Switching & Reconciliation** — Custom dashboard date picker (`/api/set_attendance_date`) isolates attendance, stats, and activity logs by calendar day and supports date-specific reset (`/api/clear_today`).

### Analytics & Executive Reporting
- **Interactive Analytics Modal (`Analytics`)** — Switch across **Week**, **Month**, and **Year** windows with `<` / `>` / `Current` navigation and Department filtering (`/api/analytics`).
- **Offline SVG Trend Visualization** — Displays stacked **On-Time / Late / Absent** bars alongside the **Attendance %** trend curve with zero external runtime dependencies.
- **Department & Student Insights** — Shows department-wise attendance rates, a **Low Attendance (`< 75%`)** alert table, and a searchable **All Students Performance Summary**.
- **HOD-Ready Export Formats (`/api/analytics/export`)**:
  - **Excel Workbook (`.xlsx`)** — Styled 4-sheet workbook (`Summary & Trends`, `Department Summary`, `Low Attendance (<75%)`, `All Students`) generated with `openpyxl`, auto-fitted columns, status highlights, and totals.
  - **Print / Save as PDF** — Opens an in-app white-paper report preview (`Back to Analytics` + `Esc` navigation and clean `@media print` pagination).
  - **Visual HTML Report (`.html`)** — Standalone offline report file with charts and summary tables ready to share.

### Student Enrollment & Management
- **5-Sample Guided Registration (`/register`)** — Captures 5 validated webcam face samples using an independent Haar cascade preview (`data/models/haarcascade_frontalface_default.xml`), temporarily holding dashboard attendance marking while the registration page is open.
- **Persistent 128-D Embeddings** — Stores per-student JSON embedding files in `data/face_embeddings/` and reference photos in `data/known_faces/`.
- **Student Manager & Daily Roster Tools** — Search, edit, and delete students (atomically cleaning DB records, embeddings, and reference photos), export daily attendance/student CSVs, and print student rosters.

### Security, Admin Sync & Notifications
- **Live `.env` Admin Sync & Override Audit Trail** — `ADMIN_USERNAME` and `ADMIN_PASSWORD` in `.env` (or OS environment variables) automatically create or update hashed `Admin` credentials in `attendance.db` on startup and whenever `.env` is edited. Manual overrides (`POST /api/attendance/manual`) require verified credentials and log an entry to `AdminOverrideLog`.
- **Multi-Provider SMS Gateway & Retry Queue** — Supports `mock`, `android` / `android_gateway` (with LAN subnet auto-discovery), `smsgate_cloud`, `fast2sms`, `twilio`, and `generic` HTTP gateways with 30-second retries and a circuit breaker (`middleware/circuit_breaker.py`).
- **Middleware & API Gateway** — Sliding-window rate limiting (`middleware/rate_limiter.py`), TTL response caching (`middleware/cache.py`), LAN service registry (`middleware/service_discovery.py`), security/request-tracing headers, optional `X-API-Key` auth, and `/api/health` (`gateway/api_gateway.py`).

---

## Getting Started

### Prerequisites
- **Python**: Version **3.12** (tested with Python 3.12.10 and `dlib` 19.24+)
- **Webcam**: USB or built-in camera
- **C++ Build Tools**: Visual Studio C++ Build Tools + CMake on Windows (or a prebuilt `dlib` wheel for Python 3.12)

### Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/Shafyydev/Face-Recognition-Attendance-System.git
   cd Face-Recognition-Attendance-System
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   # Windows:
   .\venv\Scripts\activate
   # macOS/Linux:
   source venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Create `.env` from template:**
   ```bash
   copy .env.example .env    # Windows
   cp .env.example .env      # macOS/Linux
   ```
   Update `ADMIN_USERNAME`, `ADMIN_PASSWORD`, and your SMS provider credentials inside `.env`.

### Running the Application

- **Desktop Window (Recommended):**
  ```bash
  python launcher.py
  ```
  Starts Flask, checks `/api/status`, and opens the UI inside a `pywebview` desktop window with native Save As support for `.xlsx` and `.html`/`.csv` exports.

- **Web Browser (Development Mode):**
  ```bash
  python app.py
  ```
  Starts Flask on `127.0.0.1:5000` and launches `http://127.0.0.1:5000` in your default browser.

---

## Environment Configuration

Edit `.env` (see [`.env.example`](.env.example)):

| Variable | Description | Default |
|---|---|---|
| `ADMIN_USERNAME` | Active administrator login ID (auto-synced to `admins` table) | *(unset)* |
| `ADMIN_PASSWORD` | Administrator password (auto-hashed with Werkzeug `scrypt`) | *(unset)* |
| `ATTENDANCE_DB_PATH` | Path to SQLite attendance database | `attendance.db` (beside app/exe) |
| `COLLEGE_NAME` | Institution name shown in SMS alerts and analytics reports | `St.Joseph's College of Arts & Science (Autonomous) - Cuddalore` |
| `SMS_ENABLED` | Master switch for SMS alerts (`true` / `false`) | `true` |
| `SMS_PROVIDER` | Provider (`mock`, `android`, `smsgate_cloud`, `fast2sms`, `twilio`, `generic`) | `mock` |
| `SMS_API_URL` | Local gateway URL (auto-discovered on LAN for `android` if blank) | `http://192.168.1.100:8080` |
| `SMS_API_KEY` | Provider API key or `username:password` (for `smsgate_cloud`) | *(empty)* |
| `SMS_SENDER_ID` | Sender ID header (`fast2sms` / `generic`) | `STJOSEPH` |
| `SMS_DEVICE_ID` | Optional device ID (`smsgate_cloud`) | *(empty)* |
| `TWILIO_ACCOUNT_SID` | Twilio Account SID (when `SMS_PROVIDER=twilio`) | *(empty)* |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token (when `SMS_PROVIDER=twilio`) | *(empty)* |
| `TWILIO_FROM_NUMBER` | Twilio sender number | *(empty)* |
| `RATE_LIMIT_ENABLED` | Enable in-memory API rate limiting (`true` / `false`) | `true` |
| `CACHE_ENABLED` | Enable TTL response caching (`true` / `false`) | `true` |
| `API_GATEWAY_KEY` | Optional shared key checked via `X-API-Key` or `api_key` | *(empty)* |
| `API_GATEWAY_AUTH_REQUIRED` | Require `API_GATEWAY_KEY` on `/api/*` endpoints (`true` / `false`) | `false` |

---

## Recognition & Cutoff Configuration

| Parameter | Configuration |
|---|---|
| Face encoding | 128-dimensional embeddings (`EmbeddingEncoder`) |
| Live face detection | HOG-based detection (`face_recognition`) |
| Registration preview box | Haar cascade (`haarcascade_frontalface_default.xml`) |
| Frame sampling rate | Every `3`rd frame (`PROCESS_EVERY_N_FRAMES = 3`) |
| Maximum match distance | `0.50` |
| Minimum identity margin | `0.08` |
| Confirmation consistency | `3` consecutive processed frames (`reset_after_misses = 2`) |
| Late threshold | After `08:30 AM` |
| Absent cutoff & scheduler | After `09:30 AM` |
| Low attendance alert | Below `75.0%` |
| Registration samples | `5` validated webcam frames |
| Database engine | SQLite with WAL journal mode (`NullPool`, 30s busy timeout) |
| Embedding storage | Per-student JSON files (`data/face_embeddings/<ID>.json`) |

---

## API Overview

| Category | Endpoints |
|---|---|
| **Pages** | `GET /`, `GET /register` |
| **Video & Capture** | `GET /video_feed`, `GET /registration_feed`, `GET /api/capture_frame` |
| **System & Health** | `GET /api/status`, `GET /api/health`, `GET /api/recognition_status` |
| **Attendance & Stats** | `GET /api/attendance`, `GET /api/stats`, `GET /api/activity`, `POST /api/attendance/manual`, `GET/POST /api/set_attendance_date`, `POST /api/clear_today`, `POST /api/absentee/trigger`, `GET /api/attendance/export` |
| **Analytics & Reports** | `GET /api/analytics`, `GET /api/analytics/export?format=xlsx\|html` |
| **Students & Admin** | `GET /api/students`, `POST /api/register`, `PUT /api/students/<student_id>`, `DELETE /api/students/<student_id>`, `POST /api/admin/verify` |

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Backend & API** | Python 3.12, Flask 3.0, Flask-CORS, Werkzeug Security, SQLAlchemy 2.0, SQLite (WAL) |
| **Computer Vision** | OpenCV, `face_recognition`, `dlib`, NumPy, Pillow |
| **Reporting & Export** | `openpyxl` (4-sheet `.xlsx` generation), inline SVG trend charts, printable HTML/PDF |
| **Desktop & Audio** | `pywebview`, `pyttsx3` (SAPI5 TTS daemon), Windows `multiprocessing` |
| **Resilience & Gateway** | Rate Limiter, TTL Response Cache, Circuit Breaker, Service Discovery, API Gateway |
| **Packaging & Ops** | PyInstaller (`AttendanceSystem.spec`), Inno Setup 7 (`AttendanceSystemSetup.iss`), Docker, Nginx, Kubernetes, GitHub Actions |

---

## Project Structure

```text
attendance_system/
├── app.py                          # Flask app, camera loop, REST API, date reconciliation & .env admin sync
├── analytics_service.py            # Week/Month/Year analytics aggregation, .xlsx & visual HTML/PDF builders
├── launcher.py                     # Desktop app entry point via pywebview with binary/text Save As dialog
├── notification_service.py         # Multi-provider SMS alerts, retry worker & 9:30 AM absentee scheduler
├── tts_service.py                  # Asynchronous text-to-speech announcement worker
├── check_db.py                     # CLI inspection utility for development database
├── check_packaged_db.py            # CLI inspection utility for packaged executable database
├── AttendanceSystem.spec           # PyInstaller specification for Windows EXE packaging
├── AttendanceSystemSetup.iss       # Inno Setup Windows self-folder installer script
├── build.bat                       # Data-safe Windows executable build script
├── Dockerfile                      # Multi-stage Python 3.12 Docker image
├── docker-compose.yml              # App + optional Nginx compose stack
├── requirements.txt                # Python dependencies
├── .env.example                    # Environment configuration template
├── SECURITY.md                     # Security policy and biometric privacy guidelines
├── .github/workflows/ci-cd.yml     # Lint, Windows unittest suite, Docker build & release pipeline
├── database/
│   └── models.py                   # SQLAlchemy models (Student, Attendance, ActivityLog, Admin, AdminOverrideLog)
├── face_utils/
│   ├── attendance_marker.py        # Multi-frame attendance tracking, cutoffs, Sunday & hold logic
│   ├── decision_engine.py          # Distance, margin & consecutive-frame confirmation engine
│   ├── embedding_encoder.py        # 128-D face embedding extractor
│   ├── face_embedding_store.py     # Persistent per-student JSON embedding store
│   └── recognition_worker.py       # Isolated multiprocessing recognition worker
├── gateway/
│   └── api_gateway.py              # Request tracing, security headers, optional API key auth & /api/health
├── middleware/
│   ├── cache.py                    # In-memory TTL response cache & invalidation helpers
│   ├── circuit_breaker.py          # Circuit breaker for external SMS gateway protection
│   ├── rate_limiter.py             # Thread-safe sliding-window endpoint rate limiter
│   └── service_discovery.py        # Internal/LAN service registry and health tracker
├── templates/
│   ├── dashboard.html              # Dark dashboard UI, splash screen, Analytics modal & Print/PDF preview
│   └── register.html               # 5-sample guided student enrollment UI
├── static/
│   ├── college_logo.jpg            # Institution logo used in splash screen and header
│   └── app_icon.png                # 256x256 application icon asset
├── data/
│   └── models/
│       └── haarcascade_frontalface_default.xml  # Bundled Haar cascade for registration preview
├── tools/
│   └── backup_db.py                # Online SQLite WAL-safe backup utility with rotation
├── tests/                          # Unit & integration test suite (49 tests across 8 modules)
├── nginx/nginx.conf                # Optional reverse proxy configuration
└── k8s/                            # Kubernetes manifests (configmap, deployment, service, pvc, ingress)
```

---

## Testing, Maintenance & Packaging

### Running the Test Suite
Run all 49 unit and integration tests (covering decision engine matching, `.env` admin sync, analytics & exports, date handling, late/absent SMS dispatch, Sunday mode, and audit fixes):
```powershell
# PowerShell (isolated DB and mock SMS):
$env:ATTENDANCE_DB_PATH="$env:TEMP\attendance_test.db"; $env:SMS_PROVIDER="mock"; $env:SMS_ENABLED="false"
python -m unittest discover -s tests -v
```
*(Or run `pytest` directly—`tests/conftest.py` configures an isolated temporary DB and mock SMS automatically.)*

### Database Utilities
- **Inspect development database:**
  ```bash
  python check_db.py
  ```
- **Inspect packaged build database (`dist/AttendanceSystem/attendance.db`):**
  ```bash
  python check_packaged_db.py
  ```
- **Create an online SQLite backup (keeps latest 10 snapshots in `backups/`):**
  ```bash
  python tools/backup_db.py
  ```

### Building the Windows Executable, Setup Installer & Docker Image
- **Windows EXE (PyInstaller):**
  Run `build.bat` (or `pyinstaller AttendanceSystem.spec --noconfirm`) to output `dist/AttendanceSystem/AttendanceSystem.exe` with templates, static assets, middleware/gateway packages, `analytics_service`/`openpyxl`, OpenCV/dlib models, and Haar cascade XML. Note that `build.bat` removes `dist\AttendanceSystem` before rebuilding, so back up any runtime `dist\AttendanceSystem\attendance.db` or `data\` first if running directly from `dist\`.
- **Portable Windows Installer (`Setup.exe`):**
  Compile [`AttendanceSystemSetup.iss`](AttendanceSystemSetup.iss) with Inno Setup (`ISCC.exe`) to generate `production/Face Recognition Attendance System/Setup.exe`. Copying that folder to a target PC and running `Setup.exe` unpacks the application, fresh data directories, and `.env` directly into that same folder without requiring admin privileges or hitting browser-download DLL locks.
- **Docker Compose:**
  ```bash
  docker compose up -d
  ```
  *(Webcam passthrough via `/dev/video0` applies on Linux hosts; use the native launcher or EXE on Windows for camera access.)*

---

## Privacy and Security

This application processes biometric embeddings and student attendance data. Review [SECURITY.md](SECURITY.md) and apply institutional safeguards before campus deployment:

- Obtain informed consent and institutional authorization before collecting facial data.
- Protect `attendance.db`, `data/face_embeddings/`, `data/known_faces/`, and `.env` secrets with host access controls (`production/`, `dist/`, `.env`, and `*.db` are excluded from version control via `.gitignore`).
- Enforce data retention and deletion policies (deleting a student from the UI deletes their DB records, embeddings, and reference image).
- Treat automated facial recognition as an operational aid; configured distance/margin thresholds do not provide anti-spoofing / liveness verification.

---

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.

## Repository

**[Explore the Face Recognition Attendance System on GitHub →](https://github.com/Shafyydev/Face-Recognition-Attendance-System)**

---

**Developed by Mohammed Shafiullah N**

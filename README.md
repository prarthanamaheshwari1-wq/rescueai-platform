# 🚨 RescueAI — AI-Powered Disaster Response Platform

RescueAI is an AI-assisted disaster response platform designed to improve emergency reporting, disaster information management, resource coordination, and response operations.

The platform combines modern web technologies, artificial intelligence, image processing, location-based analysis, and disaster alert monitoring to help citizens report emergencies and enable authorities to manage incidents, volunteers, and resources more effectively.

## 🌟 Key Features

### 🆘 1. Emergency Reporting
- Submit emergency and disaster-related reports.
- Provide incident descriptions and geographical coordinates.
- Capture and upload photographs as supporting evidence.
- Track submitted reports using report IDs.
- Monitor incident status and updates.

### 🤖 2. AI-Assisted Report Analysis
- Analyze emergency reports using Google Gemini.
- Assess incident severity and response priority.
- Generate structured report analysis.
- Support authorities in reviewing submitted incidents.
- Flag uncertain or invalid AI results for manual review.

### 🛡️ 3. Report Verification and Misuse Prevention
- Image authenticity analysis.
- Image source verification.
- Duplicate image and report detection.
- Perceptual hashing for identifying visually similar images.
- Incident and location consistency checks.
- Disaster source cross-checking.
- Suspicious submissions can be flagged for manual verification.

### 🌍 4. Disaster Intelligence and Alert Monitoring
- Monitor disaster-related information and events.
- Dedicated disaster intelligence dashboard.
- Weather and disaster alert cross-checking.
- Automated disaster alert ingestion from external feeds.
- Alert normalization and processing.
- Centralized alert retrieval through backend APIs.
- Browser push notifications for disaster alerts.
- Service worker support for notification delivery.

### 👥 5. Volunteer and Resource Coordination
- Volunteer information and coordination.
- Emergency resource management.
- Resource recommendations based on incident distance and availability.
- Resource assignment and status management.
- Volunteer assignment to incidents.
- Resource quantity restoration after incident resolution.

### 📊 6. Authority Dashboard
- View and manage emergency reports.
- Review AI-assisted incident analysis.
- Update incident statuses.
- Assign volunteers and emergency resources.
- Monitor disaster alerts.
- Receive browser notifications for supported alerts.
- Monitor incident and response information.

### 🔐 7. Authentication and Role-Based Access
- Secure user authentication.
- Role-based access control.
- Protected API endpoints.
- Access-token and refresh-token authentication.
- HTTP-only refresh-token cookies.
- Refresh-token rotation.
- Separate access and interfaces for citizens, volunteers, and authorities.

### 📱 8. Responsive and Security-Focused Frontend
- Responsive layouts for different screen sizes.
- Dedicated pages for reporting, tracking, dashboards, resources, and volunteers.
- Dynamic frontend-backend communication.
- Safer dynamic HTML rendering.
- URL and image-source validation.
- Security-focused rendering and navigation checks.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Frontend | HTML5, CSS3, JavaScript |
| Backend | Node.js, Express.js |
| Database | Microsoft SQL Server |
| Caching and Session Support | Redis / Memurai |
| AI Analysis | Google Gemini API |
| Machine Learning | Hugging Face Transformers |
| Image Processing | Sharp |
| Authentication | JWT, bcrypt, Redis |
| Notifications | Web Push, Service Workers |
| Testing | Node.js Test Runner |
| Version Control | Git and GitHub |

## 🏗️ Project Architecture

RescueAI follows a frontend-backend architecture with dedicated services for AI analysis, image processing, disaster alerts, and response coordination.

- **Frontend:** Provides interfaces for citizens, volunteers, and authorities.
- **Backend:** Handles API requests, authentication, report processing, alert ingestion, notifications, and business logic.
- **Database:** Microsoft SQL Server stores incident, user, resource, and assignment information.
- **Redis:** Supports authentication sessions and token management.
- **AI and Image Processing:** Analyze submitted reports and images to support verification and prioritization.
- **Alert Ingestion and Notifications:** Collect and process disaster alerts and support browser push notifications through service workers.

## 📁 Project Structure

```text
rescueai-platform/
│
├── FrontEnd/
│   ├── assets/
│   ├── css/
│   ├── js/
│   │   └── pushClient.js
│   ├── sw.js
│   └── *.html
│
├── BackEnd/
│   ├── config/
│   ├── middleware/
│   ├── routes/
│   ├── services/
│   │   └── alerts/
│   ├── tests/
│   ├── server.js
│   └── package.json
│
├── Database/
│
└── README.md
```

## ⚙️ Getting Started

### Prerequisites

Install the following software before running the project:

- Node.js
- npm
- Microsoft SQL Server
- Redis-compatible server (Redis or Memurai)
- Git

AI functionality and external integrations also require the appropriate API credentials and environment configuration.

### 1. Clone the Repository

```bash
git clone https://github.com/prarthanamaheshwari1-wq/rescueai-platform.git
cd rescueai-platform
```

### 2. Install Backend Dependencies

```bash
cd BackEnd
npm install
```

### 3. Configure Environment Variables

Create a `.env` file inside the `BackEnd` directory.

Configure the environment variables required by the backend, including:

- SQL Server database connection settings.
- Redis connection settings.
- Authentication secrets.
- Google Gemini API credentials.
- External service credentials.
- Push notification configuration, where required.

Use your own local credentials and follow the configuration expected by the backend.

**Important:** Never commit `.env` files, API keys, passwords, private keys, or authentication secrets to GitHub.

### 4. Start the Backend

From the `BackEnd` directory:

```bash
npm start
```

The backend runs on port `5000` in the local development configuration.

### 5. Run the Frontend

Open another terminal from the project root:

```bash
cd FrontEnd
npx http-server . -p 5500 -a 127.0.0.1
```

Open the frontend in your browser:

```text
http://127.0.0.1:5500
```

Make sure the database and Redis-compatible service are running before starting the backend.

Browser notifications also require browser notification permission and the appropriate push notification configuration.

## 🧪 Testing

### Backend Automated Tests

From the `BackEnd` directory:

```bash
npm test
```

The project uses the Node.js built-in test runner.

### Frontend JavaScript Syntax Checks

From the `FrontEnd` directory, using PowerShell:

```powershell
Get-ChildItem -Path . -Filter *.js -Recurse |
    ForEach-Object { node --check $_.FullName }
```

These checks help identify JavaScript syntax errors.

### Verified Test Results

Previously recorded verification results:

- Backend automated tests: 69 passed.
- Failed tests: 0.
- Database connectivity: Verified.
- Redis connectivity and authentication: Verified.
- Backend startup: Verified.
- Frontend-backend integration: Verified.
- Resource and volunteer assignment workflows: Verified.
- Disaster alert retrieval and dashboard integration: Verified.
- Browser notification delivery: Verified locally.

Test results should be re-run against the latest repository version before making a new verification claim.

## 🔒 Security Implementation

RescueAI includes security-focused implementation and review covering:

- Authentication and authorization.
- Role-based access control.
- Password hashing.
- Access-token and refresh-token management.
- Refresh-token rotation.
- HTTP-only refresh-token cookies.
- Input validation and request-origin checks.
- Protected API operations.
- Safer dynamic HTML rendering.
- URL and image-source validation.
- Duplicate and suspicious image detection.
- Environment variable protection.
- Frontend JavaScript security checks.

## 🎯 Project Objectives

The primary objective of RescueAI is to create a technology-assisted disaster response environment that helps:

- Simplify emergency reporting.
- Organize disaster-related information.
- Support AI-assisted incident analysis.
- Improve report verification.
- Assist authorities in response prioritization.
- Monitor disaster alerts.
- Coordinate volunteers and emergency resources.
- Provide better visibility into incident status and response operations.

RescueAI aims to support more organized and informed disaster-response coordination through technology.

## 👩‍💻 Developer

**Prarthana Maheshwari**

B.Tech — Computer Science and Engineering

GitHub: [prarthanamaheshwari1-wq](https://github.com/prarthanamaheshwari1-wq)

Project Repository: [RescueAI](https://github.com/prarthanamaheshwari1-wq/rescueai-platform)

## 📌 Project Status

**Current Status: Core Development and Local Integration Verification Completed**

The major frontend, backend, database, authentication, AI-assisted analysis, disaster intelligence, alert ingestion, browser notification, and resource coordination components have been implemented.

The project has passed its previously recorded backend automated tests and the local integration checks listed above.

The latest disaster alert ingestion and push notification implementation has also been committed and pushed to the main GitHub branch.

Production deployment, environment-specific validation, and additional end-to-end testing remain part of the final release preparation.

---

**RescueAI — Technology-Assisted Disaster Response and Coordination.**

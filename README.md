# 🚨 RescueAI — AI-Powered Disaster Response Platform

RescueAI is an AI-assisted disaster response platform designed to improve emergency reporting, disaster information management, resource coordination, and response operations.

The platform combines modern web technologies, artificial intelligence, image processing, and location-based analysis to help citizens report emergencies and enable authorities to manage incidents, volunteers, and resources more effectively.

---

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

### 🌍 4. Disaster Intelligence
- Disaster-related information and event monitoring.
- Dedicated disaster intelligence dashboard.
- Weather and disaster alert cross-checking.
- Access to relevant emergency information.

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
- Monitor incident and response information.

### 🔐 7. Authentication and Role-Based Access
- Secure user authentication.
- Role-based access control.
- Protected API endpoints.
- Access-token and refresh-token authentication.
- HTTP-only refresh-token cookies.
- Refresh-token rotation.
- Separate access and interfaces for citizens, volunteers, and authorities.

### 📱 8. Responsive Frontend
- Responsive layouts for different screen sizes.
- Dedicated pages for reporting, tracking, dashboards, resources, and volunteers.
- Dynamic frontend-backend communication.
- Security-focused rendering and navigation checks.

---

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
| Testing | Node.js Test Runner |
| Version Control | Git and GitHub |

---

## 🏗️ Project Architecture

RescueAI follows a frontend-backend architecture.

1. **Frontend:** Provides interfaces for citizens, volunteers, and authorities.
2. **Backend:** Handles API requests, authentication, report processing, and business logic.
3. **Database:** Microsoft SQL Server stores incident, user, resource, and assignment information.
4. **Redis:** Supports authentication sessions and token management.
5. **AI and Image Processing:** Analyze submitted reports and images to support verification and prioritization.

---

## 📁 Project Structure

```text
rescueai-platform/
│
├── FrontEnd/
│   ├── assets/
│   ├── css/
│   ├── js/
│   └── *.html
│
├── BackEnd/
│   ├── config/
│   ├── middleware/
│   ├── routes/
│   ├── services/
│   ├── tests/
│   ├── server.js
│   └── package.json
│
├── Database/
│
└── README.md
```

---

## ⚙️ Getting Started

### Prerequisites

Install the following software before running the project:

- Node.js
- npm
- Microsoft SQL Server
- Redis-compatible server (Redis or Memurai)
- Git

AI functionality also requires the appropriate API credentials.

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

Configure the required environment variables for:

- SQL Server database connection.
- Redis connection and authentication.
- Authentication secrets.
- Google Gemini API.
- Other external services used by the application.

Use your own local credentials and follow the configuration expected by the backend.

**Important:** Never commit `.env` files, API keys, passwords, or authentication secrets to GitHub.

### 4. Start the Backend

From the `BackEnd` directory:

```bash
npm start
```

The backend runs on port `5000` in the local development configuration.

### 5. Run the Frontend

Open another terminal:

```bash
cd FrontEnd
npx http-server . -p 3000
```

Open the frontend in your browser:

```text
http://127.0.0.1:3000
```

Make sure the database and Redis-compatible service are running before starting the backend.

---

## 🧪 Testing

### Backend Automated Tests

From the `BackEnd` directory:

```bash
npm test
```

The project uses the Node.js built-in test runner.

### Frontend JavaScript Syntax Checks

From the `FrontEnd` directory:

```powershell
Get-ChildItem -Path . -Filter *.js -Recurse |
    ForEach-Object { node --check $_.FullName }
```

These checks help identify JavaScript syntax errors.

### Verified Test Results

- Backend automated tests: **69 passed**
- Failed tests: **0**
- Database connectivity: Verified
- Redis connectivity and authentication: Verified
- Backend startup: Verified
- Frontend-backend integration: Verified
- Resource and volunteer assignment workflows: Verified

---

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

---

## 🎯 Project Objectives

The primary objective of RescueAI is to create a technology-assisted disaster response environment that helps:

- Simplify emergency reporting.
- Organize disaster-related information.
- Support AI-assisted incident analysis.
- Improve report verification.
- Assist authorities in response prioritization.
- Coordinate volunteers and emergency resources.
- Provide better visibility into incident status and response operations.

RescueAI aims to support more organized and informed disaster-response coordination through technology.

---

## 👩‍💻 Developer

**Prarthana Maheshwari**

B.Tech — Computer Science and Engineering

GitHub: [prarthanamaheshwari1-wq](https://github.com/prarthanamaheshwari1-wq)

Project Repository: [RescueAI](https://github.com/prarthanamaheshwari1-wq/rescueai-platform)

---

## 📌 Project Status

**Core development and integration verification completed.**

The major frontend, backend, database, authentication, AI-assisted analysis, disaster intelligence, and resource coordination components have been implemented.

The project has successfully passed its current backend automated tests and the integration checks performed in the local development environment.

**Current status:** Ready for final presentation and deployment preparation.

Production deployment, environment-specific validation, and additional end-to-end testing may be performed before a public release.

---

*RescueAI — Technology-Assisted Disaster Response and Coordination.*

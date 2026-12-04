# 🚨 RescueAI — AI-Powered Disaster Response Platform

RescueAI is an AI-assisted disaster response platform that combines emergency reporting, artificial intelligence, disaster intelligence, resource coordination, and robotics simulation to support more organized disaster-response operations.

<<<<<<< HEAD
The platform combines modern web technologies, artificial intelligence, image processing, and location-based analysis to help citizens report emergencies and enable authorities to manage incidents, volunteers, and resources more effectively.

---
=======
The platform enables citizens to submit emergency reports, helps authorities analyze and verify incidents, provides disaster alert monitoring, and supports the coordination of volunteers and emergency resources.

RescueAI also includes a ROS 2-based robotics simulation with LiDAR sensing, obstacle detection, emergency stopping, and autonomous patrol capabilities.
>>>>>>> origin/main

## 🌟 Key Features

### 🆘 1. Emergency Reporting
- Submit emergency and disaster-related reports.
- Provide incident descriptions and geographical coordinates.
- Upload photographs as supporting evidence.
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
- Perceptual hashing for visually similar images.
- Incident and location consistency checks.
- Disaster source cross-checking.
- Suspicious submissions flagged for manual verification.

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

<<<<<<< HEAD
---
=======
### 🤖 9. Robotics Simulation and Autonomous Patrol

RescueAI includes a ROS 2-based robotics simulation designed to explore how autonomous robotic systems can support disaster-response environments.

Implemented capabilities include:

- Simulated rescue rover with a custom URDF robot model.
- Gazebo-based disaster-response and warehouse simulation environment.
- LiDAR sensor integration for environmental perception.
- LaserScan (`/scan`) and PointCloud2 (`/scan/points`) topic support.
- ROS-Gazebo communication through parameter bridges.
- Autonomous patrol node with LiDAR-based obstacle avoidance.
- Safe-stop node for emergency obstacle stopping.
- Configurable obstacle-stop threshold of 0.60 metres.
- Robot movement and velocity control through `/cmd_vel`.
- Simulation support for odometry, camera, IMU, and transform data.
- Launch configuration for starting the simulation and related ROS nodes.

The robotics module provides a simulation foundation for exploring autonomous navigation and safer movement in disaster-response scenarios.
>>>>>>> origin/main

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
<<<<<<< HEAD
| Testing | Node.js Test Runner |
=======
| Notifications | Web Push, Service Workers |
| Robotics Middleware | ROS 2 |
| Robotics Simulation | Gazebo |
| Robot Description | URDF |
| Robot Programming | Python |
| Robotics Sensors | LiDAR |
| Testing | Node.js Test Runner, ROS 2 package build tools |
>>>>>>> origin/main
| Version Control | Git and GitHub |

---

## 🏗️ Project Architecture

<<<<<<< HEAD
RescueAI follows a frontend-backend architecture.

1. **Frontend:** Provides interfaces for citizens, volunteers, and authorities.
2. **Backend:** Handles API requests, authentication, report processing, and business logic.
3. **Database:** Microsoft SQL Server stores incident, user, resource, and assignment information.
4. **Redis:** Supports authentication sessions and token management.
5. **AI and Image Processing:** Analyze submitted reports and images to support verification and prioritization.

---
=======
RescueAI follows a modular architecture combining web-based disaster management with a dedicated robotics simulation module.

- **Frontend:** Interfaces for citizens, volunteers, and authorities.
- **Backend:** API requests, authentication, report processing, alert ingestion, notifications, and business logic.
- **Database:** Microsoft SQL Server stores incident, user, resource, and assignment information.
- **Redis:** Supports authentication sessions and token management.
- **AI and Image Processing:** Analyze submitted reports and images to support verification and prioritization.
- **Alert Ingestion and Notifications:** Collect and process disaster alerts and support browser push notifications.
- **Robotics Module:** ROS 2 and Gazebo-based rescue rover simulation with LiDAR sensing, obstacle avoidance, and autonomous patrol capabilities.
>>>>>>> origin/main

## 📁 Project Structure

```text
rescueai-platform/
│
├── FrontEnd/
│   ├── assets/
│   ├── css/
│   ├── js/
<<<<<<< HEAD
=======
│   │   ├── pushClient.js
│   │   └── ...
│   ├── sw.js
>>>>>>> origin/main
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
├── Robotics/
│   └── rescueai_sim/
│       ├── launch/
│       │   └── rescue_sim.launch.py
│       ├── rescueai_sim/
│       │   ├── auto_patrol.py
│       │   └── safe_stop.py
│       ├── urdf/
│       │   └── rescue_bot.urdf
│       ├── worlds/
│       ├── setup.py
│       └── README.md
│
└── README.md
```

---

## ⚙️ Getting Started

### Prerequisites

Install the following software before running the web platform:

- Node.js
- npm
- Microsoft SQL Server
- Redis-compatible server (Redis or Memurai)
- Git

<<<<<<< HEAD
AI functionality also requires the appropriate API credentials.
=======
For the robotics simulation, you will also need:

- ROS 2
- Gazebo with compatible ROS 2 integration
- Python
- `colcon` build tools
- Required ROS 2 and Gazebo packages

AI functionality and external integrations require appropriate API credentials and environment configuration.
>>>>>>> origin/main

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

### 6. Robotics Simulation

The robotics package is located at:

```text
Robotics/rescueai_sim/
```

It contains the ROS 2 package, robot description, simulation launch files, and autonomous patrol and safety nodes.

For robotics-specific installation, workspace setup, dependencies, and simulation launch instructions, refer to:

`Robotics/rescueai_sim/README.md`

The ROS 2 package should be built and launched in a compatible ROS 2 workspace with the required Gazebo integration installed.

## 🧪 Testing and Verification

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

### Robotics Package Verification

<<<<<<< HEAD
- Backend automated tests: **69 passed**
- Failed tests: **0**
- Database connectivity: Verified
- Redis connectivity and authentication: Verified
- Backend startup: Verified
- Frontend-backend integration: Verified
- Resource and volunteer assignment workflows: Verified

---
=======
The robotics module has previously undergone the following local checks:

- URDF parsing using `check_urdf`.
- ROS 2 package build using `colcon build`.
- Gazebo simulation launch.
- Robot spawning in the simulation.
- ROS-Gazebo bridge initialization.
- LiDAR topic bridge configuration.
- Simulation shutdown and node cleanup.

### Previously Recorded Backend Verification

Previously recorded results include:

- Backend automated tests: 69 passed.
- Failed tests: 0.
- Database connectivity: Verified.
- Redis connectivity and authentication: Verified.
- Backend startup: Verified.
- Frontend-backend integration: Verified.
- Resource and volunteer assignment workflows: Verified.
- Disaster alert retrieval and dashboard integration: Verified.
- Browser notification delivery: Verified locally.

These are historical verification results. Re-run the relevant tests against the latest repository version before making a new release or claiming current test status.
>>>>>>> origin/main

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

The primary objective of RescueAI is to create a technology-assisted disaster-response environment that helps:

- Simplify emergency reporting.
- Organize disaster-related information.
- Support AI-assisted incident analysis.
- Improve report verification.
- Assist authorities in response prioritization.
- Coordinate volunteers and emergency resources.
- Explore autonomous robotic assistance through simulation.
- Improve visibility into incident status and response operations.

RescueAI aims to support more organized and informed disaster-response coordination through AI, software engineering, and robotics.

---

## 👩‍💻 Developer

**Prarthana Maheshwari**

B.Tech — Computer Science and Engineering

GitHub: [prarthanamaheshwari1-wq](https://github.com/prarthanamaheshwari1-wq)

Project Repository: [RescueAI](https://github.com/prarthanamaheshwari1-wq/rescueai-platform)

---

## 📌 Project Status

<<<<<<< HEAD
**Core development and integration verification completed.**

The major frontend, backend, database, authentication, AI-assisted analysis, disaster intelligence, and resource coordination components have been implemented.

The project has successfully passed its current backend automated tests and the integration checks performed in the local development environment.

**Current status:** Ready for final presentation and deployment preparation.

Production deployment, environment-specific validation, and additional end-to-end testing may be performed before a public release.

---

*RescueAI — Technology-Assisted Disaster Response and Coordination.*
=======
**Current Status: Core Platform and Robotics Integration Implemented — Further Validation and Release Preparation Ongoing**

The project includes:

- Emergency reporting and incident tracking.
- AI-assisted report analysis and image verification.
- Disaster intelligence and alert ingestion.
- Browser push notifications.
- Volunteer and resource coordination.
- Authentication and role-based access.
- Responsive frontend interfaces.
- ROS 2 and Gazebo-based rescue rover simulation.
- LiDAR-based obstacle detection and autonomous patrol.
- Emergency obstacle-stop functionality.

The robotics integration has been committed and pushed to the `main` GitHub branch.

Production deployment, environment-specific validation, updated end-to-end testing, and final release preparation remain part of the development roadmap.

**Primary GitHub development branch: `main`**

All future project commits and pushes should be made to `main`.

---

**RescueAI — Technology-Assisted Disaster Response, Intelligence, Coordination, and Robotics.**
>>>>>>> origin/main

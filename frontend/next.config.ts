import type { NextConfig } from "next";

const backendUrl = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const collectionRoutes = [
  "tna",
  "employees",
  "skills",
  "job-skills",
  "courses",
  "course-certificates",
  "course-skills",
  "skill-assessments",
  "competency-frameworks",
  "course-sessions",
  "training-plans",
  "plan-courses",
  "enrollments",
  "session-attendance",
  "session-feedback",
  "enrollment-assessments",
];

const nextConfig: NextConfig = {
  async rewrites() {
    return [
      { source: "/api/auth/:path*", destination: `${backendUrl}/auth/:path*` },
      { source: "/api/invitations/:path*", destination: `${backendUrl}/invitations/:path*` },
      ...collectionRoutes.map((route) => ({
        source: `/api/${route}`,
        destination: `${backendUrl}/api/${route}/`,
      })),
      { source: "/api/:path*", destination: `${backendUrl}/api/:path*` },
    ];
  },
};

export default nextConfig;

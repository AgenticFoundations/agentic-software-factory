import ArrowForward from "@mui/icons-material/ArrowForward";
import ForumOutlined from "@mui/icons-material/ForumOutlined";
import LanOutlined from "@mui/icons-material/LanOutlined";
import WebOutlined from "@mui/icons-material/WebOutlined";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { Link } from "@tanstack/react-router";
import { useId, type JSX } from "react";

import factoryAssembly from "@/assets/factory-assembly.jpg";
import { coverStyles } from "@/theme";

const workflow = [
  {
    title: "Brief the team",
    description:
      "Describe what you want to build to the product manager agent and refine the requirements together.",
    icon: <ForumOutlined />,
  },
  {
    title: "Follow the work",
    description:
      "See which agents are working, what they are building, and how they hand tasks to each other.",
    icon: <LanOutlined />,
  },
  {
    title: "Review the result",
    description:
      "Open a live application preview and bring feedback back to the project conversation.",
    icon: <WebOutlined />,
  },
];

export function HomePage(): JSX.Element {
  const workflowHeadingId = useId();
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <Container
        component="main"
        maxWidth="lg"
        className="flex flex-col gap-5 py-3 sm:gap-6 sm:py-5"
      >
        <Paper
          sx={coverStyles}
          elevation={0}
          className="relative isolate overflow-hidden"
        >
          <img
            alt=""
            src={factoryAssembly}
            className="pointer-events-none block h-20 w-full object-cover object-right sm:absolute sm:inset-0 sm:-z-20 sm:size-full sm:object-contain"
          />
          <div className="flex flex-col items-start gap-2 px-3 py-3 sm:px-6 sm:py-9">
            <Typography
              component="h1"
              variant="h2"
              className="max-w-md text-balance"
            >
              A workspace for your AI engineering team
            </Typography>
            <Typography variant="body1" className="max-w-sm text-pretty">
              Agentic Software Factory is a self-hostable platform for building
              software with a team of agents. Each project gets its own runtime
              and sandboxes.
            </Typography>
            <Button
              component={Link}
              to="/projects"
              variant="contained"
              endIcon={<ArrowForward />}
            >
              Open projects
            </Button>
          </div>
        </Paper>
        <section
          aria-labelledby={workflowHeadingId}
          className="flex flex-col gap-3"
        >
          <div>
            <Typography id={workflowHeadingId} component="h2" variant="h5">
              Inside a project
            </Typography>
            <Typography color="textSecondary">
              Project creation and configuration are available today. The
              planned agent workflow has three stages.
            </Typography>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            {workflow.map(({ title, description, icon }) => (
              <div
                key={title}
                className="flex flex-col items-start gap-1 border-t border-divider pt-2"
              >
                {icon}
                <Typography component="h3" variant="subtitle1">
                  {title}
                </Typography>
                <Typography variant="body2" color="textSecondary">
                  {description}
                </Typography>
              </div>
            ))}
          </div>
        </section>
      </Container>
    </div>
  );
}

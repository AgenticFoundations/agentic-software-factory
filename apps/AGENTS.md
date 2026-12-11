# apps

Everything ASF deploys, one folder each: `control_plane` with the `web` UI it serves (released together as the control plane), `project_runtime` (released as the harness) and `sandbox_runtime`. An app keeps its features in folders inside it (`src/asf_<app>/<feature>/`); its boundaries are import-linter contracts, not separate packages. Apps never import each other.

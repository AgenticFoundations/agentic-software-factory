# sandbox_runtime

The helper inside each sandbox: SWE-ReX's server (`swerex-remote`), which the project runtime calls through SWE-ReX's client to run commands. Released with the harness in the sandbox image; it takes `swe-rex` from the same workspace lock as the runtime, so server and client are always the same version.

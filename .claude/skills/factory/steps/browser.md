# Looking at a page

Other jobs run dev servers and browsers on this machine at the same time.

1. Start the dev server from AGENTS.md in the worktree, in the background, on
   the port from your prompt.
2. Use the `agent-browser` CLI (run `agent-browser skills get core` first to
   learn it). Pass `--session <job-id>-owner` or `--session <job-id>-verifier`,
   whichever you are, on every call, so no other agent drives your browser.
3. Look at it at desktop and phone widths.
4. The verifier doesn't sign in or submit forms: the dev server may talk to
   real services. The owner does so only with the test setup AGENTS.md describes.
5. When you're done, close the session (`agent-browser --session <name> close`)
   and stop your server by the PID listening on your port
   (`lsof -tiTCP:<port> -sTCP:LISTEN`). Never kill by process name.

# Linking an office PC (the agent) to the server

The agent needs exactly one setting: the address of your SQUAREM server. For this deployment use `https://www.app.squarem.in`. Everything else is done in the web console. There is no shared API key in the agent; each worker or manager signs in with their employee ID and PC PIN after an admin approves the PC. The website password is separate.

## Steps

1. **Sign in to the console** at `https://<your domain>` as an administrator.
2. **Add the person.** Open **People**, add a person with role *Worker* or *Manager* and a 4–8 digit **PC PIN**; type an **employee id** (for example `EMP014`) or leave it blank to get the next `SQ-001`-style number, shown in the People list. They type the employee id and the PIN into the agent. Assign the person to at least one active project as a team member with allocated hours (a manager can be both project manager and team member). Managers also need a separate website password.
3. **Point the agent at the server.** On the office PC open `%ProgramData%\ConsultAgent\config.json` (the file is created on the first run of the agent) and set the address. Change only this line and keep every other key as it is:

   ```json
   "api_base_url": "https://www.app.squarem.in",
   ```

   Also make sure `"mock_api": false`. Use `https://`, no path and no trailing `/agent`. Save the file and restart the agent.
4. **Start the agent and attempt sign-in.** The PC registers with the server and appears under **Devices** as *Pending*.
5. **Approve the PC.** In the console open **Devices**, find the PC by its name and approve it. Until then every sign-in is refused.
6. **The person signs in** in the agent with the employee id and PIN, picks a project and task and starts work.
7. **What appears in the console:** the worker shows as active on **Live** within about a minute; hours, project usage, breaks and overtime fill in as heartbeats arrive; uploaded files appear under the project's files; the end-of-day report appears under Reports; an administrator exit or an unexpected end of a session raises an alert.

## Check the link without a PC

From any computer with Python 3:

```sh
python3 tools/agent_sim.py --base-url https://www.app.squarem.in \
  --admin-user admin --admin-pass '<password>' --employee-id SIM001 --pin 482913 --device-id sim-pc-1 --approve
```

It pretends to be an agent (register, sign in, session, heartbeats, breaks, upload, daily report) and prints PASS or FAIL for each step. With `--approve` it creates the worker `SIM001`, approves the device and assigns a project; add `--cleanup` to remove them again. Run it without `--approve` to test an existing, already approved worker and PC.

## Troubleshooting

| What the agent or sim shows | Cause | Fix |
| --- | --- | --- |
| 403 "Device not approved" (or "Unknown device") | The PC is still pending, was blocked, or never registered | Approve it on **Devices**. If it is missing, check the address and restart the agent so it registers. |
| 401 "Invalid credentials" | Wrong employee id or PIN, or the person is inactive | Check the employee id on **People**, set a new PIN, make sure the person is active. |
| 429 "Too many requests" | Sign-in rate limit (120 per minute per IP for agents) | Wait a minute. Many PCs behind one office address can share the limit; retry later. |
| Timestamps look wrong, hours on the wrong day | The PC clock or time zone is off (the server uses Asia/Kolkata for days) | Fix the Windows time and time zone, turn on automatic time sync. |
| Certificate or "connection reset" errors | DNS not pointing at the server yet, or Caddy has no certificate yet; the PC date is far off; a proxy intercepts HTTPS | Check `dig +short <domain>`, look at `docker compose ... logs web`, fix the PC date, ask IT to allow the domain. |
| Cannot connect / timeout | Firewall: ports 80 and 443 closed on the server, or blocked on the office network | Open 80/443 on the server; test `https://<domain>/api/health` in a browser on the PC. |
| Works in the browser but the agent says offline | `api_base_url` has a typo, `http://` instead of `https://`, or `mock_api` is still true | Fix `config.json` and restart the agent. |

## Temporary administration access

A permanent Administrator can open **People → Admin access** for a Manager, tick **Allow this manager to administer the workspace**, and choose 1 day, 7 days, 30 days, or **Until revoked**. The manager keeps their Manager role and PC PIN. Only a permanent Administrator can grant or remove this access. Expired access stops working automatically, including for already signed-in sessions. Open **People → Edit** to change a person’s name, email, or designation; use **Reset PC PIN** to set a manager’s agent PIN.

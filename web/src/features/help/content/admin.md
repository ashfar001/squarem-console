# Managing your workspace

The administration area brings together team accounts, trusted computers and hourly cost rates. Only administrators can open these screens. Project managers can manage their assigned projects, but cannot see individual cost rates or approve computers.

## People

Open People to see your team, email addresses, roles and account status. Search accepts a name, email, designation or employee ID. Use the Worker, Manager and Disabled tabs to narrow the list. The summary cards always describe the complete workspace.

Choose Add team member to create a worker or manager. Enter a full name, valid email and unique username. A designation helps other administrators understand the person's work. A worker uses the PC agent; a manager uses the web console for assigned projects. The employee ID is assigned automatically. Duplicate usernames and email addresses are rejected, including differences in letter case.

You can disable an account after confirming the change. Existing projects and work history remain available. Use Enable to restore a disabled account. Your own administrator account cannot be disabled here. Use Reset PIN (workers) or Reset password (managers) to set new credentials; they are stored hashed and cannot be read back.

## Devices

A new computer can wait in Pending until an administrator reviews it. Check the assigned person, operating system, IP address and last seen date before approving it. Approve allows the device to connect the PC agent. Block marks it as blocked. Both actions ask for confirmation, so you can cancel before changing access. A blocked device can be approved again if appropriate. Its earlier work history is retained.

## Cost rates

Hourly rates are private to administrators and are shown in rupees. Each record has a person, hourly amount and effective date. Choose Add cost rate, select a team member and enter a positive amount with up to two decimal places. A person cannot have two rates with the same effective date. Earlier records remain in history when a new rate is added.

Current identifies the latest rate effective today. Future rates are Scheduled; older entries are Historical. Rates are append-only: adding a rate keeps the earlier ones. The missing-rate notice lists active workers or managers who have no rate effective today. Add an appropriate rate before relying on complete labour estimates. Historical session costs use the rate effective for their date.

All changes are saved on the server and recorded in the audit log. Employee ids number themselves (SQ-001, SQ-002 and so on) when you leave the field blank.

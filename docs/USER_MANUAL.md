# SkillBridge User Manual

This guide is for the people who use SkillBridge day to day: **HR administrators**, who load and
maintain employee skill profiles, and **project managers**, who create roles and review the
recommended internal candidates. For installation and development, see the [README](../README.md).

In this release, SkillBridge has no graphical interface of its own. You use it through the
interactive API page that opens in any web browser, described below.

## 1. Getting started

1. Ask your administrator for the SkillBridge address. On a local install it is
   `http://localhost:8000/docs`.
2. Open that address in a web browser. You'll see a list of actions grouped under **profiles**
   and **roles**.
3. To use an action, click it to expand it, click **Try it out**, fill in the fields, and click
   **Execute**. The result appears below under **Response body**.

A `200` or `201` code under the response means the action worked. Other codes are explained in
[Section 6](#6-messages-and-what-to-do).

## 2. Loading employee profiles (HR administrators)

The fastest way to add employees is to upload a spreadsheet saved as a CSV file.

**Prepare the file.** Use these column headings in the first row:

| Column | Required | What to enter |
|---|---|---|
| `full_name` | Yes | The employee's name |
| `email` | Yes | Their work email; this is how SkillBridge recognizes the same person |
| `skills` | Yes | Skills separated by semicolons, for example `Python; SQL; Project Scheduling` |
| `department` | No | Their department |
| `summary` | No | A sentence or two about their work |

In Excel, choose **File > Save As > CSV UTF-8 (Comma delimited)**. A file can hold up to 1,000
employees and be up to 1 MB. A ready-made example is in `data/sample_profiles.csv`.

**Upload it.**

1. Open **POST /profiles/import**, click **Try it out**, and choose your file.
2. Click **Execute**.
3. Read the result: `created` is how many new employees were added, `updated` is how many existing
   employees (matched by email) were changed, and `errors` lists any rows that couldn't be loaded.

**Fixing rejected rows.** A bad row never stops the rest of the file. Each error tells you the line
number in your spreadsheet (line 1 is the heading row), the column, and the problem. Fix those rows
and upload the file again; employees who were already loaded are simply updated, not duplicated.

**Adding or checking one person.** Use **POST /profiles** to add a single employee, **GET /profiles**
to list everyone, and **GET /profiles/{employee_id}** to look up one person.

**Writing skills that match well.** SkillBridge compares the wording of skills, so clear, common
names work best. Write "Incident Response" rather than an internal code or abbreviation, and list
specific tools ("Splunk", "Terraform") along with broader skills.

## 3. Creating a role (project managers)

1. Open **POST /roles** and click **Try it out**.
2. Replace the example with your role, for example:

   ```json
   {
     "title": "Security Analyst",
     "description": "Monitor alerts and lead incident response for the new project.",
     "required_skills": ["Incident Response", "SIEM", "Splunk", "Threat Hunting"],
     "status": "open"
   }
   ```

3. Click **Execute** and note the `id` in the response. You'll use it to find candidates.

Use **GET /roles** to see your roles. Filling in `status` with `open`, `filled`, or `closed` shows
only roles in that state.

## 4. Finding internal candidates (the AI feature)

1. Open **GET /roles/{role_id}/matches**, click **Try it out**, and enter the role's `id`.
2. Optionally set `limit` (1 to 50) for how many candidates to return. The default is 10.
3. Click **Execute**.

Candidates come back best match first. For each one you'll see:

| Field | Meaning |
|---|---|
| `full_name`, `email` | Who the candidate is |
| `score` | How closely their profile matches the role, from -1 to 1. Higher is a closer match |
| `matched_skills` | The role's required skills that also appear on their profile |

**Reading the results.** The score compares the meaning of the role and the profile, so a candidate
can rank well even when their skills are worded differently from the role. Use `matched_skills` to
see the overlap at a glance, and compare scores within the same role rather than across roles.

**Recommendations, not decisions.** The ranking helps you find people you might otherwise miss.
It doesn't know about availability, career goals, or experience that isn't written in a profile.
Talk with candidates and their managers before making a staffing decision, and look past the first
few names, since a small score difference doesn't mean a meaningful difference in ability.

## 5. Keeping results accurate

- **Keep profiles current.** Upload an updated spreadsheet whenever skills change. Matching always
  uses the latest profile.
- **If someone seems missing,** check their profile with **GET /profiles/{employee_id}**. A missing
  or vaguely worded skill is the most common reason a strong candidate ranks low.
- **Every recommendation is recorded** with the model version that produced it, so results can be
  reviewed later if a decision is questioned.

## 6. Messages and what to do

| Code | Message | What it means | What to do |
|---|---|---|---|
| 400 | "Upload must be a .csv file." | The file isn't a CSV | Save it as **CSV UTF-8** and upload again |
| 400 | "Missing required column(s)..." | A heading is missing or misspelled | Check the headings in Section 2 |
| 400 | "File must be UTF-8 encoded CSV." | The file was saved in another format | Save it as **CSV UTF-8** |
| 400 | "File has more than 1000 rows." | Too many employees in one file | Split it into files of 1,000 or fewer |
| 404 | "Profile not found." / "Role not found." | That id doesn't exist | Check the id with **GET /profiles** or **GET /roles** |
| 409 | "An employee with this email already exists." | The email is already in use | Use the import to update the person instead |
| 413 | "File is larger than..." | The file is over the size limit | Split it into smaller files |
| 422 | (a list of field problems) | A field is missing, too long, or not allowed | Correct the field named in the message |
| 503 | "AI model unavailable." | The matching model isn't running | Try again shortly; contact your administrator if it continues |
| 503 | "Database unavailable" | The database can't be reached | Contact your administrator |

## 7. Privacy

Skill profiles contain employees' names, work emails, and skills, which are personal data. Share
match results only with the people involved in staffing the role, and don't upload information
beyond what a role match needs. This release doesn't yet require a login, so it should only be run
on a protected internal network with sample or approved data.

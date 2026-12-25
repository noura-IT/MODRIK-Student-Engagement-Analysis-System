# MODRIK user guide

MODRIK helps university staff see where students may need attention, using three dimensions: **Attendance**, **Academic performance** and **Study commitment**. Each person sees only what their role needs. This guide has one section per role. Everyone should read section 1.

## 1. For everyone

**Signing in.** Open the MODRIK address your administrator gave you and enter your username and password. New accounts start with a temporary password; MODRIK asks you to choose a new one straight away (at least 12 characters, not a common word or pattern, not containing your username). Choosing a new password signs you out of every other device. After 30 minutes without activity, or 8 hours in total, you are signed out and must sign in again. Five wrong passwords lock your account for 15 minutes.

**The screen.** The menu on the left (a **Menu** button on a phone) shows only the pages your role may use, under the MODRIK logo. **Sign out** is at the bottom of the menu. **My account** shows your details and lets you change your password. **About** explains what MODRIK is for, how the Engagement Percentage is calculated, its components and weights, and what the levels mean.

**What the numbers mean.** The *Engagement Percentage* is MODRIK's own index from 0 to 100: 40% attendance, 40% academic performance, 20% study commitment (study commitment is weekly study hours as a share of a 30-hour reference). A student is *Low* below 60, *Medium* from 60 up to 80, and *High* from 80. These are positions on this index. **They are not scientifically validated measurements of real engagement.** The sample data behind this version appears synthetic. Treat every score, level and recommendation as a prompt for a conversation, never as a verdict.

**Recommendations** are simple rules, not predictions. When attendance, academic grades, Study Commitment or the Engagement Percentage fall below their thresholds, MODRIK raises a concern for that student, says why (for example "Attendance is 52.00%, below the 60% threshold") and suggests an action. There is no follow-up workflow: a recommendation exists while its concern holds and disappears by itself when the situation no longer applies. From any recommendation you can **Open student** or **Generate PDF**: the report (about that one concern) opens in a viewer inside MODRIK, so nothing is downloaded; use **Print** in the viewer, or **Open in a new tab**. Academic grade concerns go to the student's **Academic Advisor**; attendance, Engagement Percentage and Study Commitment concerns go to the **Instructor**.

**Finding a student.** The search box accepts part of a name or part of an ID, with or without the S (for example `willi`, `1004` or `s100`), in any letter case, and forgives small spelling mistakes (`jhon` finds John). Matches appear under the box as you type, best match first, with name, ID and department so you can pick the right one; the list below narrows at the same time.

**Your privacy rule.** Do not share screenshots or exports outside the people who need them. Student details are confidential.

## 2. Instructor

You work with the **Engagement Percentage, grades, attendance and Study Commitment** of the students assigned to you.

**What you can see:** for your assigned students only (your **My Students** page): identity details (including e-mail), attendance, study hours and Study Commitment, the Total Grade and its six components, the Engagement Percentage and level. Nothing about students who are not assigned to you. You cannot edit records.

1. **My Students.** Search by ID, name or e-mail; filter by level or by whether a student has concerns; sort by attendance, Total Grade, study hours or Engagement Percentage. If the list is empty, no students have been assigned to you yet; ask an administrator.
2. **Student profile.** A header with the key figures, the student's current recommendations, a grade table with the department average, the Engagement Percentage with its three dimensions, and contact information (the e-mail is shown for information only; MODRIK does not send e-mail).
3. **Recommendations.** Concerns about your students: low attendance, low Engagement Percentage and low study commitment (academic grade concerns go to the advisor). Each row has the student, the concern, an explanation, a suggested action, **Open student** and **Generate PDF**. The PDF is an **attendance**, **study commitment** or **Engagement Percentage** report that contains only what is relevant to that concern.

## 3. Academic advisor

You work with the **grades** of the students assigned to you.

**What you can see:** for your assigned students only: identity details and grades (Midterm, Final, Assignments, Quizzes, Participation, Projects, Total Grade and letter grade, with the department average beside each). You **cannot see attendance, study hours, or the Engagement Percentage and level**, and you only receive academic recommendations, worded without any other data.

1. **My Students.** Search, sort by name or Total Grade, open a student. The profile shows a grade table with the weakest and strongest component marked and the department average for comparison. Each grade is a single value, so MODRIK cannot show trends over time.
2. **Recommendations.** Low-academic-grades concerns for your students, with **Open student** and **Generate PDF** (an **academic report**: the six components, the Total Grade, department averages, a chart and the suggested action).
3. You cannot change grades or manage accounts.

## 4. Coordinator

There is **one Coordinator for the whole university**. You see **statistics and comparisons only, for all departments: never individual students or identities.**

1. **University dashboard** shows, for all departments together: the number of students, how many have concerns and which kinds, the Low, Medium and High engagement shares, average Engagement Percentage, attendance, Total Grade and study commitment, the score histogram, and a **department comparison** (mean engagement, share of students with concerns, concerns by type, level shares, with charts and a table).
2. **Department** shows the same figures for one department you choose.
3. There is no student list, no names and no way to open a student. If you type a student address by hand, MODRIK sends you back to the dashboard and the server refuses the request. Recommendations are not available to your role.
## 5. Administrator

You manage the whole system. Your menu has more pages than anyone else's.

**Overview.** University-wide figures, the score histogram with the cutoffs, concerns by type, and a comparison of departments.

**Department.** The same figures for one department (choose it from the list).

**Students and student detail.** The full directory, with search, filters (department, level, concerns) and sorting. A student page shows identity, the grade table, the Engagement Percentage with its three dimensions, recommendations, **Responsible staff** (who is assigned to this student, with Remove and Assign), and the change history. To correct a record use **Edit record**: change the numbers, say why, and save. MODRIK records who changed what and when, recomputes the score and level, and updates the recommendations to match.

**Recommendations.** The concerns of all students, with filters, the responsible role and the staff assigned to each student (a warning appears when nobody is assigned), **Open student** and **Generate PDF**.

**Users and assignments.**
- **Create user:** username, name and role. MODRIK shows the **temporary password once**; give it to the person safely. Only one Coordinator can be active, and the Coordinator has no department.
- **Edit:** change name, role or e-mail, or deactivate (deactivating ends their sessions at once). The last active administrator cannot be removed.
- **Reset password:** signs the person out everywhere and creates a new temporary password.
- **Students:** for instructors and advisors, choose which students are theirs (their **My Students**): add or remove student IDs, or add or remove a whole department at once. The same assignment can be changed from a student's page (**Responsible staff**). Nobody is assigned automatically, and staff see only the students assigned to them. There are no dates or terms on assignments.

**Roles and permissions.** A table of what the Instructor, Academic Advisor and Coordinator may do (everything not granted is denied), editable per cell. Your own Administrator access is fixed and does not appear here, so it cannot be removed or restricted by accident. Cells marked **Not allowed** are fixed limits of a role (for example the advisor can never see attendance, and the Coordinator can never see students). Below the table, **individual grants** give one person an extra permission within those limits, optionally until a date, with a reason.

**Engagement settings.** The formula weights (they must add up to 1), the study reference hours, the Low and High cutoffs, the recommendation thresholds and when a student's priority is raised. Who receives each recommendation type is shown but fixed. Changing anything follows three steps: **Preview effect** (shows how many students would change level and how recommendations would change, and saves nothing), **Save as new version** (inactive), then **Activate** from the version list (recomputes everything). Older versions are kept, so you can return to the approved values by activating version 1.

**Login History and Logout History.** Two focused views of the audit records: every sign-in attempt (successful, failed or locked out) and every sign-out. A session that expires from inactivity is not a sign-out and is not listed.

**Audit log.** Sign-ins and failures, lockouts, password changes and resets, account and permission changes, student edits, configuration changes, recomputations and exports. Entries cannot be edited.

**Dataset Update.** Download all scores as a CSV (student IDs and scores, no names; treat it as confidential), or recompute all scores. Importing the dataset is a command-line task (see the installation guide).

## 6. Getting help

If something looks wrong, note the time and what you did, and tell the administrator; the audit log lets them find what happened. For questions about what the scores mean or whether they are suitable for a decision, start with **About**.

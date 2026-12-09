# RosterIQ_project
# RosterIQ – Design Decisions & Technical Approach

## 1. How did you model employees, brands, processes, pods, and their relationships?

I used a relational database (SQLite) to organize workforce information and connect different entities.

- **Employees:** Store employee details, employment type, working capacity, availability, and pod association.
- **Brands:** Store brand details and staffing requirements.
- **Processes:** Represent the work performed for each brand and its staffing requirements.
- **Pods:** Group employees into teams.
- **Employee Assignments:** Connect employees with brands and processes, including primary and backup roles.
- **Working Rules and Calendars:** Manage shifts, weekly offs, and process schedules.
- **Leave and Comp-Off:** Store leave requests and their approval status.
- **Roster Records:** Maintain generated rosters and their versions.

I chose SQLite because it is lightweight and suitable for this application. Separating the information into related tables also makes the system easier to manage.

## 2. How does your system generate a roster and determine whether it satisfies the required constraints?

The system uses a rule-based scheduling approach. It checks employee availability, process requirements, and working-hour limits before assigning tasks.

The process works as follows:

1. The user selects the month and year.
2. The system loads employees, brands, processes, and assignments.
3. It checks weekly offs, approved leaves, comp-offs, and employee availability.
4. It checks process operating days and calendars.
5. Processes with fewer eligible employees are prioritized.
6. Employees are selected in the order of primary, dedicated backup, and floating backup.
7. Monthly workload is considered when selecting employees with the same priority.
8. Available time slots are allocated while preventing overlapping assignments.
9. The generated roster is saved in the database with version information.

**Working-hour rules:**
- Full-time employees: 8 hours per day, divided into two 4-hour tasks.
- Part-time employees: 6 hours per day, divided into two 3-hour tasks.

If no eligible employee is available, the system reports a coverage shortage instead of forcing an incorrect assignment.

## 3. How did you handle the difference between single-resource brands and brands with multiple employees?

I used different staffing structures depending on each brand's requirements.

**Single-resource brands:**

Nykaa, boAt, Myntra, Mamaearth, Nike, Apple, Sephora, and Walmart have:
- 1 primary full-time employee.
- 1 dedicated backup employee.

**Multi-employee brands:**

Amazon and Flipkart have:
- 3 primary employees each.
- 3 dedicated backup employees each.

**Floating backups:**

The remaining 2 employees act as floating backups and can support different brands when required.

This structure helps maintain brand coverage even when primary employees are unavailable.

## 4. What happens when an employee manages all processes for a brand but is unavailable on a required working day?

Before assigning a task, the system checks whether the employee is available.

If the employee is unavailable due to approved leave, comp-off, weekly off, or partial-day unavailability, the scheduler looks for another eligible resource.

The priority is:

1. Available primary employees.
2. Dedicated backups for that brand.
3. Floating backups.

If no eligible employee is available, the system records a coverage shortage. The Conflict Detection module identifies the issue, and Backup Resource Recommendations can suggest suitable employees for the operations manager to review.

## 5. How does your system handle conflicting requirements or insufficient staffing?

I implemented conflict detection to identify scheduling problems and staffing shortages.

The system checks for issues such as:

- Employees scheduled during approved leave or comp-off.
- Assignments during weekly offs or unavailable periods.
- Overlapping employee assignments.
- Working-hour and task-duration violations.
- Assignments outside their effective dates.
- Processes scheduled on non-operating days or closed dates.
- Insufficient staffing and coverage shortages.

The Conflict Detection page provides a summary and detailed report. It also includes backup resource recommendations to help the operations manager review possible solutions.

Instead of silently ignoring problems, the system reports them for review.

## 6. Which parts of the process did you automate, and which did you leave under human control? Why?

I automated repetitive scheduling tasks while keeping important management decisions under human control.

**Automated activities:**
- Monthly roster generation.
- Employee availability and working-hour checks.
- Primary and backup resource selection.
- Time-slot allocation and overlap prevention.
- Leave, comp-off, and weekly-off validation.
- Process calendar validation.
- Workload-based employee selection.
- Conflict and shortage detection.
- Fair weekly-off distribution.
- Backup resource recommendations.
- Roster regeneration after approved leave or comp-off.
- Roster storage and CSV export.

**Human-controlled activities:**
- Adding and updating employees, brands, processes, and pods.
- Managing employee assignments and working rules.
- Reviewing and approving leave and comp-off requests.
- Reviewing conflicts and backup recommendations.
- Making workforce configuration decisions.

I chose this approach because scheduling can follow predefined rules, but decisions such as leave approval should remain under management control.

## 7. If the company doubled its team and brand count, what would you change about your solution?

If the company grows, I would focus on database performance and scheduling scalability.

My improvements would include:

- Moving from SQLite to PostgreSQL for better support for larger datasets and concurrent users.
- Adding database indexes to improve query performance.
- Improving the scheduling engine to handle more employees, brands, and processes.
- Using background jobs for large roster-generation tasks.
- Adding more automated tests for scheduling rules and edge cases.
- Improving workload and resource-utilization reports.

For more complex scheduling requirements, I would also consider Google OR-Tools in the future.

## 8. If you had one additional week to work on this, what would you improve first?

I would first focus on improving roster reliability and making the application easier for operations managers to use.

My priorities would be:

1. **Automated Testing:** Add more test cases for leave, weekly offs, overlapping assignments, and staffing shortages.
2. **Roster Views:** Add separate pod-wise, brand-wise, process-wise, and employee-wise views.
3. **Roster Editing:** Allow validated editing of generated roster entries.
4. **Conflict Reporting:** Make conflict explanations clearer and easier to understand.
5. **Workload Balancing:** Further improve workload distribution and backup utilization.

These improvements would make RosterIQ more useful for everyday workforce management.

## Technology Stack & Tools Used

Technology / Tool   Purpose 

| Python            Main programming language for application and scheduling logic. 
| Streamlit         Interactive web application and user interface. 
| SQLite            Relational database for workforce and roster information. 
| SQL               Database queries and data management. 
| Pandas            Tabular data processing, roster display, and CSV preparation. 
| Datetime          Date calculations and scheduling periods. 
| Calendar          Monthly calendar and working-day calculations. 
| HTML and CSS      Customizing the application interface. 
| CSV               Exporting roster, conflict, and report information. 
| Excel             Bulk employee data import and configuration templates. 
| Git and GitHub    Source-code management and version control. 
| VS Code           Development environment. 

## Key Implementation Highlights

- Modular Python application built using Streamlit.
- SQLite relational database for workforce management.
- Rule-based monthly roster generation.
- Primary, dedicated backup, and floating backup allocation.
- Full-time and part-time working-hour restrictions.
- Employee leave, comp-off, and weekly-off validation.
- Process operating calendar validation.
- Workload-based resource selection and time-slot allocation.
- Conflict detection and staffing shortage reports.
- Fair weekly-off distribution.
- Backup resource recommendations.
- Automatic roster regeneration after approved leave or comp-off.
- Roster version storage and CSV export.
  
- ## Project Structure
The RosterIQ project includes:

**Main Files**
- `app.py` – Main application.
- `requirements.txt` – Project dependencies.
- `data/rosteriq.db` – SQLite database.
- `README.md` – Project documentation.

**Modules (11 Python files)**
- `assignments.py` – Employee assignments.
- `brands.py` – Brand management.
- `conflict_management.py` – Conflict detection and backup recommendations.
- `database.py` – Database operations.
- `employees.py` – Employee management.
- `fair_weekly_offs.py` – Fair weekly-off distribution.
- `leave_management.py` – Leave and comp-off management.
- `pods.py` – Pod management.
- `processes.py` – Process management.
- `roster_generator.py` – Monthly roster generation.
- `working_rules.py` – Working rules and calendars.

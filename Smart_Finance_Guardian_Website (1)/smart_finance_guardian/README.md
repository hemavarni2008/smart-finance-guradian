# Smart Finance Guardian

A student-focused Flask + HTML/CSS prototype for personal finance tracking.

## Run locally
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Create and activate a virtual environment (optional but recommended).
4. Install dependencies: `pip install -r requirements.txt`
5. Start the app: `python app.py`
6. Open `http://127.0.0.1:5000`

## Demo administrator
- Email: `admin@guardian.local`
- Password: `Admin@123`

Register a normal account to use the student dashboard.

## Included
- Registration and login with hashed passwords
- Income and expense entry, history and deletion
- Dashboard totals and category chart
- Rule-based UPI transaction risk indicators
- Monthly category budget planner
- Savings goals
- Rule-based financial assistant
- Weekly/monthly/yearly transaction report filters and CSV export
- Administrator overview and flagged transaction review

## Important project notes
This is an educational prototype. Fraud alerts use transparent example rules, not a trained AI model or live bank/UPI connection. Do not enter real bank credentials, UPI PINs, OTPs or sensitive financial information. Before a real deployment, add CSRF protection, stronger validation, persistent per-user budget storage, secure production secret management, HTTPS, audit logging, rate limiting, tests and a properly evaluated fraud-detection model. The assistant is rule-based and does not call an external AI service.

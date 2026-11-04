ROLES: list[dict[str, str]] = [
    {"id": "backend-engineer", "name": "Backend Engineer"},
    {"id": "sales-executive", "name": "Sales Executive"},
    {"id": "customer-success-associate", "name": "Customer Success Associate"},
    {"id": "marketing-coordinator", "name": "Marketing Coordinator"},
    {"id": "finance-analyst", "name": "Finance Analyst"},
]

QUESTIONS: list[dict[str, object]] = [
    {
        "id": "Q1",
        "position": 1,
        "prompt": "Tell us about a piece of work you are proud of. What was your part in it?",
        "guide": [
            "Cannot name a piece of work, or describes the team's work with no personal part.",
            "Names a piece of work but the personal contribution stays vague.",
            "Clear personal contribution and a result someone could check.",
            "Clear contribution, a measured result, and what they would do differently.",
        ],
    },
    {
        "id": "Q2",
        "position": 2,
        "prompt": "Describe a time you had to meet a tight deadline. What did you do?",
        "guide": [
            "No real example, or the deadline was simply missed with no reflection.",
            "An example, but the actions are generic, such as working late.",
            "Specific actions taken, including what was cut or delegated, and the outcome.",
            "Specific actions, a trade-off made on purpose, the outcome, and how they prevent a repeat.",
        ],
    },
    {
        "id": "Q3",
        "position": 3,
        "prompt": "Tell us about a disagreement with a colleague. How did you resolve it?",
        "guide": [
            "Blames the colleague, or says they never disagree with anyone.",
            "Describes the disagreement but not how it ended.",
            "Explains both views, how they listened, and how it was resolved.",
            "Explains both views, changed their own mind where fair, and the working relationship after.",
        ],
    },
    {
        "id": "Q4",
        "position": 4,
        "prompt": "Tell us about a mistake you made at work. What did you learn?",
        "guide": [
            "No real mistake, or the mistake was someone else's.",
            "A real mistake, but the lesson is generic.",
            "Owns the mistake, how it was found, and a specific lesson.",
            "Owns it, how the damage was contained, and a concrete change to how they work now.",
        ],
    },
    {
        "id": "Q5",
        "position": 5,
        "prompt": "How do you decide what to work on first when everything feels urgent?",
        "guide": [
            "No method, or whoever shouts loudest.",
            "A general method with no example.",
            "A clear way of ranking work, with a real example.",
            "A clear way of ranking by impact, a real example, and how they tell others what waits.",
        ],
    },
    {
        "id": "Q6",
        "position": 6,
        "prompt": "What have you learned recently, and how did you learn it?",
        "guide": [
            "Nothing specific.",
            "Names a topic but not how it was learned or used.",
            "A specific skill, how it was learned, and where it was used.",
            "A specific skill, a deliberate way of learning it, and a measured effect on their work.",
        ],
    },
]

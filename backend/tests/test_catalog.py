from app.catalog import QUESTIONS, ROLES


def test_catalog_matches_the_requirements_wording():
    assert [(role["id"], role["name"]) for role in ROLES] == [
        ("backend-engineer", "Backend Engineer"),
        ("sales-executive", "Sales Executive"),
        ("customer-success-associate", "Customer Success Associate"),
        ("marketing-coordinator", "Marketing Coordinator"),
        ("finance-analyst", "Finance Analyst"),
    ]
    assert [(question["id"], question["position"], question["prompt"]) for question in QUESTIONS] == [
        ("Q1", 1, "Tell us about a piece of work you are proud of. What was your part in it?"),
        ("Q2", 2, "Describe a time you had to meet a tight deadline. What did you do?"),
        ("Q3", 3, "Tell us about a disagreement with a colleague. How did you resolve it?"),
        ("Q4", 4, "Tell us about a mistake you made at work. What did you learn?"),
        ("Q5", 5, "How do you decide what to work on first when everything feels urgent?"),
        ("Q6", 6, "What have you learned recently, and how did you learn it?"),
    ]
    guides = {question["id"]: question["guide"] for question in QUESTIONS}
    assert guides["Q1"] == [
        "Cannot name a piece of work, or describes the team's work with no personal part.",
        "Names a piece of work but the personal contribution stays vague.",
        "Clear personal contribution and a result someone could check.",
        "Clear contribution, a measured result, and what they would do differently.",
    ]
    assert guides["Q2"] == [
        "No real example, or the deadline was simply missed with no reflection.",
        "An example, but the actions are generic, such as working late.",
        "Specific actions taken, including what was cut or delegated, and the outcome.",
        "Specific actions, a trade-off made on purpose, the outcome, and how they prevent a repeat.",
    ]
    assert guides["Q3"] == [
        "Blames the colleague, or says they never disagree with anyone.",
        "Describes the disagreement but not how it ended.",
        "Explains both views, how they listened, and how it was resolved.",
        "Explains both views, changed their own mind where fair, and the working relationship after.",
    ]
    assert guides["Q4"] == [
        "No real mistake, or the mistake was someone else's.",
        "A real mistake, but the lesson is generic.",
        "Owns the mistake, how it was found, and a specific lesson.",
        "Owns it, how the damage was contained, and a concrete change to how they work now.",
    ]
    assert guides["Q5"] == [
        "No method, or whoever shouts loudest.",
        "A general method with no example.",
        "A clear way of ranking work, with a real example.",
        "A clear way of ranking by impact, a real example, and how they tell others what waits.",
    ]
    assert guides["Q6"] == [
        "Nothing specific.",
        "Names a topic but not how it was learned or used.",
        "A specific skill, how it was learned, and where it was used.",
        "A specific skill, a deliberate way of learning it, and a measured effect on their work.",
    ]

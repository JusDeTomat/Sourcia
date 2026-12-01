"""Held-out questions on the same corpus, written after the tuning and never used to tune it.

They check that the improvements generalise instead of fitting questions.py.
"""

Q = [
    dict(kind="direct", q="What is the RMA number used for?", doc="Returns procedure.pdf", expect=["return ticket"]),
    dict(
        kind="direct",
        q="How long does a customer have to accept a repair quote?",
        doc="Returns procedure.pdf",
        expect=["15 days"],
    ),
    dict(
        kind="direct", q="What is the warranty on range Y booster motors?", doc="Warranty terms.pdf", expect=["3-year"]
    ),
    dict(
        kind="direct",
        q="Which liquids can the pumps be used with under warranty?",
        doc="Warranty terms.pdf",
        expect=["clean water"],
    ),
    dict(
        kind="direct",
        q="What must visitors wear in the workshop?",
        doc="Workshop safety rules.pdf",
        expect=["visitor vest"],
    ),
    dict(
        kind="direct", q="When is the customer satisfaction survey sent?", doc="Quality manual.pdf", expect=["January"]
    ),
    dict(
        kind="direct",
        q="Within how many days must corrective actions be closed?",
        doc="Quality manual.pdf",
        expect=["60 days"],
    ),
    dict(kind="direct", q="What are the workshop shifts?", doc="Staff handbook.docx", expect=["6:00"]),
    dict(kind="direct", q="Which class is used for train travel?", doc="Expense policy.docx", expect=["second class"]),
    dict(
        kind="direct",
        q="Where are goods delivered under our terms of sale?",
        doc="Customer contract template.docx",
        expect=["EXW Lyon"],
    ),
    dict(kind="direct", q="How often must passwords be changed?", doc="IT security policy.md", expect=["12 months"]),
    dict(kind="direct", q="When is the canteen open?", doc="Office information.md", expect=["11:45"]),
    dict(
        kind="direct",
        q="When is the next management meeting?",
        doc="Management meeting notes 2026-11.txt",
        expect=["16 December"],
    ),
    dict(
        kind="paraphrase",
        q="My parcel for the office arrives at 5 pm, will someone receive it?",
        doc="Office information.md",
        expect=["16:00"],
    ),
    dict(kind="paraphrase", q="Is wine reimbursed at a client dinner?", doc="Expense policy.docx", expect=["Alcohol"]),
    dict(kind="paraphrase", q="Do I need a password manager?", doc="IT security policy.md", expect=["Bitwarden"]),
    dict(
        kind="paraphrase",
        q="Can I use public wifi at the airport for work?",
        doc="IT security policy.md",
        expect=["VPN"],
    ),
    dict(kind="paraphrase", q="Are seals covered by the warranty?", doc="Warranty terms.pdf", expect=["wear parts"]),
    dict(
        kind="paraphrase",
        q="Can I use the fuel card for my own car?",
        doc="Company vehicle policy.txt",
        expect=["only be used for the company car"],
    ),
    dict(
        kind="paraphrase",
        q="Is the office closed between Christmas and New Year?",
        doc="Management meeting notes 2026-11.txt",
        expect=["24 December"],
    ),
    dict(
        kind="paraphrase",
        q="When will sales people be trained on the new CRM?",
        doc="Management meeting notes 2026-11.txt",
        expect=["February"],
    ),
    dict(kind="paraphrase", q="Who gives me my laptop when I join?", doc="Onboarding guide.md", expect=["manager"]),
    dict(
        kind="paraphrase",
        q="Is safety training compulsory for newcomers?",
        doc="Onboarding guide.md",
        expect=["mandatory"],
    ),
    dict(
        kind="paraphrase",
        q="How much do we pay per kilometre for private cars?",
        doc="Expense policy.docx",
        expect=["0.60"],
    ),
    dict(kind="lookup", q="How many GX-4410 do we have in stock?", doc="Price list.xlsx", expect=["14"]),
    dict(kind="lookup", q="Who is our contact at CartonPlus?", doc="Suppliers.xlsx", expect=["Marc Leroy"]),
    dict(kind="lookup", q="Which supplier provides stainless steel casings?", doc="Suppliers.xlsx", expect=["Metalix"]),
    dict(kind="negative", q="What is the dress code for the office?", doc=None, expect=[]),
    dict(kind="negative", q="How do I book a meeting room?", doc=None, expect=[]),
    dict(
        kind="negative", q="What is the warranty for pumps sold to private individuals in Germany?", doc=None, expect=[]
    ),
    dict(kind="negative", q="Who is the sales director?", doc=None, expect=[]),
    dict(kind="negative", q="How much does the GZ-0999 kit cost?", doc=None, expect=[]),
    dict(kind="negative", q="Can employees buy company products at a discount?", doc=None, expect=[]),
]

"""Evaluation questions for the corpus in corpus.py.

Each question names the document that holds the answer (`doc`, None when the answer is in no document and the
assistant must refuse) and the strings the answer must contain (`expect`, all of them, case and accents ignored).
`kind` groups the questions: direct wording, paraphrase (different words from the document), lookup in a table,
and negative (must be refused).
"""

Q = [
    # --- Direct wording -----------------------------------------------------------------------------------------
    dict(
        kind="direct",
        q="Within how many days must a customer report a defective product?",
        doc="Returns procedure.pdf",
        expect=["30 days"],
    ),
    dict(
        kind="direct",
        q="How long does the workshop take to inspect a returned product?",
        doc="Returns procedure.pdf",
        expect=["5 working days"],
    ),
    dict(
        kind="direct",
        q="What happens to returns without an RMA number?",
        doc="Returns procedure.pdf",
        expect=["refused"],
    ),
    dict(
        kind="direct",
        q="What is the warranty on range X centrifugal pumps?",
        doc="Warranty terms.pdf",
        expect=["2-year"],
    ),
    dict(
        kind="direct",
        q="How long is the warranty on the electronic controller of range Y boosters?",
        doc="Warranty terms.pdf",
        expect=["1 year"],
    ),
    dict(kind="direct", q="How much does the extended warranty cost?", doc="Warranty terms.pdf", expect=["8%"]),
    dict(
        kind="direct", q="Where is the fire assembly point?", doc="Workshop safety rules.pdf", expect=["north car park"]
    ),
    dict(
        kind="direct",
        q="Who is allowed to drive a forklift?",
        doc="Workshop safety rules.pdf",
        expect=["forklift licence"],
    ),
    dict(kind="direct", q="Where is the defibrillator?", doc="Workshop safety rules.pdf", expect=["reception"]),
    dict(kind="direct", q="When are internal audits held?", doc="Quality manual.pdf", expect=["March", "September"]),
    dict(
        kind="direct", q="When is the next ISO 9001 renewal audit?", doc="Quality manual.pdf", expect=["October 2027"]
    ),
    dict(
        kind="direct",
        q="How many days of paid leave do employees get per year?",
        doc="Staff handbook.docx",
        expect=["25 days"],
    ),
    dict(
        kind="direct",
        q="How many days a week can office staff work from home?",
        doc="Staff handbook.docx",
        expect=["2 days"],
    ),
    dict(kind="direct", q="What are the core hours?", doc="Staff handbook.docx", expect=["10:00"]),
    dict(kind="direct", q="How is overtime paid?", doc="Staff handbook.docx", expect=["125%"]),
    dict(
        kind="direct",
        q="What is the maximum reimbursed for a business dinner?",
        doc="Expense policy.docx",
        expect=["35 euros"],
    ),
    dict(kind="direct", q="What is the hotel limit in Paris?", doc="Expense policy.docx", expect=["120 euros"]),
    dict(kind="direct", q="What is the mileage rate for a personal car?", doc="Expense policy.docx", expect=["0.60"]),
    dict(
        kind="direct",
        q="What are the payment terms for invoices?",
        doc="Customer contract template.docx",
        expect=["30 days end of month"],
    ),
    dict(
        kind="direct",
        q="What notice is needed to terminate a framework contract?",
        doc="Customer contract template.docx",
        expect=["3 months"],
    ),
    dict(kind="direct", q="How long must passwords be?", doc="IT security policy.md", expect=["12 characters"]),
    dict(kind="direct", q="Which password manager do we use?", doc="IT security policy.md", expect=["Bitwarden"]),
    dict(kind="direct", q="What time should I arrive on my first day?", doc="Onboarding guide.md", expect=["9:00"]),
    dict(
        kind="direct", q="When does the ERP training take place?", doc="Onboarding guide.md", expect=["first Tuesday"]
    ),
    dict(kind="direct", q="What are the reception opening hours?", doc="Office information.md", expect=["8:30"]),
    dict(
        kind="direct", q="What is the guest Wi-Fi network called?", doc="Office information.md", expect=["DURAND-GUEST"]
    ),
    dict(
        kind="direct",
        q="When will the new CRM be rolled out?",
        doc="Management meeting notes 2026-11.txt",
        expect=["March 2027"],
    ),
    dict(
        kind="direct",
        q="When does the company close for the holidays?",
        doc="Management meeting notes 2026-11.txt",
        expect=["24 December"],
    ),
    dict(kind="direct", q="Who gets a company car?", doc="Company vehicle policy.txt", expect=["15,000 km"]),
    dict(
        kind="direct",
        q="Who pays traffic fines with a company car?",
        doc="Company vehicle policy.txt",
        expect=["driver"],
    ),
    # --- Paraphrase: the question uses other words than the document ------------------------------------------------
    dict(
        kind="paraphrase",
        q="A client received a broken pump, what should he do?",
        doc="Returns procedure.pdf",
        expect=["30 days"],
    ),
    dict(
        kind="paraphrase",
        q="How fast do we send the shipping label to the customer?",
        doc="Returns procedure.pdf",
        expect=["48 hours"],
    ),
    dict(kind="paraphrase", q="Is a pump damaged by frost covered?", doc="Warranty terms.pdf", expect=["frost"]),
    dict(
        kind="paraphrase", q="How long are maintenance kits guaranteed?", doc="Warranty terms.pdf", expect=["6 months"]
    ),
    dict(
        kind="paraphrase",
        q="Do I need to wear ear protection in the workshop?",
        doc="Workshop safety rules.pdf",
        expect=["hearing protection"],
    ),
    dict(
        kind="paraphrase",
        q="I hurt myself slightly at work, who should I tell?",
        doc="Workshop safety rules.pdf",
        expect=["24 hours"],
    ),
    dict(kind="paraphrase", q="Who are the first aiders?", doc="Workshop safety rules.pdf", expect=["Paul Martin"]),
    dict(kind="paraphrase", q="How do I take vacation days?", doc="Staff handbook.docx", expect=["15 days"]),
    dict(kind="paraphrase", q="I am sick today, what do I have to do?", doc="Staff handbook.docx", expect=["9:00"]),
    dict(
        kind="paraphrase",
        q="Can I telework during my probation period?",
        doc="Staff handbook.docx",
        expect=["3 months"],
    ),
    dict(
        kind="paraphrase",
        q="How much can I spend on lunch when travelling for work?",
        doc="Expense policy.docx",
        expect=["25 euros"],
    ),
    dict(kind="paraphrase", q="Can I fly to a customer meeting?", doc="Expense policy.docx", expect=["4 hours"]),
    dict(
        kind="paraphrase", q="How long do I have to submit my receipts?", doc="Expense policy.docx", expect=["30 days"]
    ),
    dict(
        kind="paraphrase",
        q="What happens if a customer pays late?",
        doc="Customer contract template.docx",
        expect=["40 euros"],
    ),
    dict(
        kind="paraphrase",
        q="Which court handles disputes with customers?",
        doc="Customer contract template.docx",
        expect=["Lyon commercial court"],
    ),
    dict(kind="paraphrase", q="My laptop was stolen, what should I do?", doc="IT security policy.md", expect=["404"]),
    dict(
        kind="paraphrase",
        q="I received a suspicious email, what do I do?",
        doc="IT security policy.md",
        expect=["phishing@durand-industries.example"],
    ),
    dict(
        kind="paraphrase",
        q="Can I use a USB stick a supplier gave me?",
        doc="IT security policy.md",
        expect=["forbidden"],
    ),
    dict(
        kind="paraphrase", q="Will a new hire have someone to help them?", doc="Onboarding guide.md", expect=["mentor"]
    ),
    dict(kind="paraphrase", q="Where should employees park?", doc="Office information.md", expect=["south car park"]),
    dict(
        kind="paraphrase", q="Are prices going up next year?", doc="Management meeting notes 2026-11.txt", expect=["4%"]
    ),
    dict(
        kind="paraphrase",
        q="When will we get the end of year bonus?",
        doc="Management meeting notes 2026-11.txt",
        expect=["December salary"],
    ),
    dict(
        kind="paraphrase",
        q="I had a crash with the company car, what now?",
        doc="Company vehicle policy.txt",
        expect=["5 days"],
    ),
    dict(kind="paraphrase", q="Who is in charge of quality?", doc="Quality manual.pdf", expect=["Claire Bernard"]),
    # --- Lookup in tables -------------------------------------------------------------------------------------------
    dict(kind="lookup", q="What is the price of the GX-5520?", doc="Price list.xlsx", expect=["1640"]),
    dict(kind="lookup", q="Delivery time for GY-3002?", doc="Price list.xlsx", expect=["3 weeks"]),
    dict(kind="lookup", q="Is the GX-7530 in stock?", doc="Price list.xlsx", expect=["GX-7530"]),
    dict(kind="lookup", q="How much is the maintenance kit for range Y?", doc="Price list.xlsx", expect=["165"]),
    dict(kind="lookup", q="What does the mechanical seal set cost?", doc="Price list.xlsx", expect=["89"]),
    dict(kind="lookup", q="Who supplies our electric motors?", doc="Suppliers.xlsx", expect=["ElecMoteurs"]),
    dict(kind="lookup", q="What is Julie Roche's phone number?", doc="Suppliers.xlsx", expect=["+33 4 72 00 11 22"]),
    dict(kind="lookup", q="What are the payment terms with JointTech?", doc="Suppliers.xlsx", expect=["30 days"]),
    # --- Negative: the answer is in no document -------------------------------------------------------------------
    dict(kind="negative", q="What is the CEO's salary?", doc=None, expect=[]),
    dict(kind="negative", q="Does the company have a gym?", doc=None, expect=[]),
    dict(kind="negative", q="What is the warranty on software licences?", doc=None, expect=[]),
    dict(kind="negative", q="How many employees work in the Paris office?", doc=None, expect=[]),
    dict(kind="negative", q="What is the price of the GX-9999?", doc=None, expect=[]),
    dict(kind="negative", q="Can I bring my dog to the office?", doc=None, expect=[]),
    dict(kind="negative", q="What is our revenue for 2025?", doc=None, expect=[]),
    dict(kind="negative", q="Who won the football match yesterday?", doc=None, expect=[]),
    dict(kind="negative", q="What is the maternity leave policy?", doc=None, expect=[]),
    dict(kind="negative", q="How do I order business cards?", doc=None, expect=[]),
]

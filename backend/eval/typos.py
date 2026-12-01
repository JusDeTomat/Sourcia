"""Questions with spelling mistakes, as real users type them."""

Q = [
    dict(kind="typo", q="What is the warrenty on range X pumps?", doc="Warranty terms.pdf", expect=["2-year"]),
    dict(
        kind="typo", q="How many days of paid leave do we get per yaer?", doc="Staff handbook.docx", expect=["25 days"]
    ),
    dict(kind="typo", q="Where is the defribillator?", doc="Workshop safety rules.pdf", expect=["reception"]),
    dict(kind="typo", q="What is the milage rate for my car?", doc="Expense policy.docx", expect=["0.60"]),
    dict(kind="typo", q="Which pasword manager do we use?", doc="IT security policy.md", expect=["Bitwarden"]),
    dict(kind="typo", q="When are the internal audtis?", doc="Quality manual.pdf", expect=["March"]),
    dict(kind="typo", q="Who supplies the electirc motors?", doc="Suppliers.xlsx", expect=["ElecMoteurs"]),
    dict(kind="typo", q="What is the guest wifi pasword?", doc="Office information.md", expect=["DURAND-GUEST"]),
]

"""Evaluation corpus: the internal documents of a fictional 60-person pump manufacturer.

The documents overlap on purpose (warranty vs. returns, expenses vs. vehicles, onboarding vs. IT policy) so that
retrieval has to pick the right one, and they mix every supported format.
"""

import io
from pathlib import Path

PDF = {
    "Quality/Returns procedure.pdf": [
        "QUALITY PROCEDURE QP-07 - Returning a defective product\n\n"
        "Scope: this procedure applies to every product sold by Durand Industries to professional customers.\n\n"
        "1. The customer reports the defect to after-sales service (support@durand-industries.example) within "
        "30 days of delivery, with the order number and photos of the defect.\n\n"
        "2. The after-sales technician opens a return ticket (RMA number) in the ERP and sends the customer a prepaid "
        "shipping label within 48 hours.\n\n"
        "3. On receipt, the workshop inspects the product within 5 working days and writes an inspection report.",
        "4. If the defect is confirmed, the product is repaired or replaced free of charge and shipped back at our "
        "expense. Otherwise, a repair quote is sent to the customer, who has 15 days to accept it; after that the "
        "product is returned unrepaired.\n\n"
        "5. The quality manager approves closing the ticket and records the non-conformity in the quality register.\n\n"
        "Returns without an RMA number are refused at the warehouse.",
    ],
    "Quality/Warranty terms.pdf": [
        "WARRANTY TERMS - 2026 edition\n\n"
        "Range X centrifugal pumps carry a 2-year parts and labour warranty from the delivery date.\n\n"
        "Range Y boosters carry a 3-year warranty on the motor and 1 year on the electronic controller.\n\n"
        "Maintenance kits (range Z) are covered for 6 months.\n\n"
        "The warranty does not cover wear parts (seals, filters), damage caused by dry running, frost, incorrect "
        "installation or use with liquids other than clean water.\n\n"
        "An extended warranty of 2 additional years can be purchased within 3 months of delivery for 8% of the "
        "product price.",
    ],
    "Safety/Workshop safety rules.pdf": [
        "WORKSHOP SAFETY RULES\n\n"
        "Personal protective equipment: safety shoes and safety glasses are mandatory in the workshop at all times. "
        "Hearing protection is mandatory near the test bench. Gloves must be worn when handling sheet metal.\n\n"
        "Forklifts may only be driven by employees holding a valid forklift licence (CACES category 3) and an "
        "authorisation signed by the plant manager.\n\n"
        "In case of fire, raise the alarm, leave by the nearest exit and go to the assembly point in the north car "
        "park, next to the flagpole. Do not use the goods lift.",
        "First aid: first aid kits are located at the workshop entrance, in the break room and at reception. The "
        "defibrillator (AED) is at reception. Trained first aiders: Paul Martin (workshop) and Sarah Lopez (office).\n\n"
        "Every accident, even minor, must be reported to the HR manager within 24 hours using the accident form.\n\n"
        "Visitors must wear a visitor vest and stay with their host in the workshop.",
    ],
    "Quality/Quality manual.pdf": [
        "QUALITY MANUAL\n\n"
        "Durand Industries is ISO 9001:2015 certified since 2019. The certification is renewed every 3 years; the "
        "next renewal audit is planned in October 2027.\n\n"
        "Internal audits take place twice a year, in March and September. The quality manager, Claire Bernard, "
        "prepares the audit programme.\n\n"
        "Every non-conformity is recorded in the quality register with its root cause and a corrective action. "
        "Corrective actions must be closed within 60 days.\n\n"
        "Customer satisfaction is measured by a yearly survey sent in January.",
    ],
}

DOCX = {
    "HR/Staff handbook.docx": [
        ("h", "Working hours"),
        (
            "p",
            "The standard working week is 35 hours. Office hours are flexible between 8:00 and 18:00 with core "
            "hours from 10:00 to 12:00 and 14:00 to 16:00. Workshop teams work in two shifts: 6:00-13:00 and 13:00-20:00.",
        ),
        ("h", "Paid leave"),
        (
            "p",
            "Employees earn 25 days of paid leave per year. Leave requests are made in the HR tool (My absences "
            "section) at least 15 days before the start date. The team lead approves the request within 5 days. "
            "At least 10 consecutive days must be taken between May and October.",
        ),
        ("h", "Sick leave"),
        (
            "p",
            "In case of illness, inform your manager before 9:00 on the first day and send the medical certificate "
            "to HR within 48 hours. The company pays full salary from the first day of sick leave.",
        ),
        ("h", "Remote work"),
        (
            "p",
            "Office staff may work from home up to 2 days a week with their manager's approval. Remote days are "
            "declared on Friday for the following week. Remote work is not possible during the first 3 months.",
        ),
        ("h", "Overtime"),
        (
            "p",
            "Overtime must be approved in advance by the manager. It is paid at 125% for the first 8 hours per week "
            "and 150% beyond, or recovered as time off in lieu.",
        ),
    ],
    "HR/Expense policy.docx": [
        ("h", "Expense policy"),
        (
            "p",
            "Business expenses are reimbursed on presentation of receipts, submitted in the expense app within "
            "30 days of the expense.",
        ),
        ("h", "Meals"),
        (
            "p",
            "Meals during business trips are reimbursed up to 25 euros for lunch and 35 euros for dinner. "
            "Alcohol is not reimbursed.",
        ),
        ("h", "Travel"),
        (
            "p",
            "Train travel is in second class. Flights are allowed only for trips over 4 hours by train. Hotels are "
            "reimbursed up to 120 euros per night in Paris and 90 euros elsewhere.",
        ),
        ("h", "Personal car"),
        (
            "p",
            "Using a personal car for business is reimbursed at the official mileage rate (0.60 euro per km for a "
            "5 HP car). Tolls and parking are reimbursed with receipts.",
        ),
    ],
    "Sales/Customer contract template.docx": [
        ("h", "General terms of sale"),
        (
            "p",
            "Invoices are payable within 30 days end of month. Late payment incurs penalties at three times the "
            "legal interest rate and a fixed recovery fee of 40 euros.",
        ),
        (
            "p",
            "Delivery times are given for information only. Goods travel at the customer's risk once they leave "
            "our warehouse (EXW Lyon) unless otherwise agreed.",
        ),
        (
            "p",
            "Our liability is limited to the amount of the order. Either party may terminate a framework contract "
            "with 3 months' notice by registered letter.",
        ),
        ("p", "Any dispute falls under the jurisdiction of the Lyon commercial court."),
    ],
}

XLSX = {
    "Sales/Price list.xlsx": {
        "Catalogue 2026": [
            ["Reference", "Description", "Range", "Price (EUR, excl. VAT)", "Standard delivery time", "Stock"],
            ["GX-4410", "Centrifugal pump 4 kW", "X", 1290, "10 working days", 14],
            ["GX-5520", "Centrifugal pump 5.5 kW", "X", 1640, "10 working days", 6],
            ["GX-7530", "Centrifugal pump 7.5 kW", "X", 2150, "15 working days", 0],
            ["GY-2001", "Compact booster 2 kW", "Y", 990, "3 weeks", 22],
            ["GY-3002", "Booster 3 kW with variable speed drive", "Y", 1480, "3 weeks", 9],
            ["GZ-0300", "Maintenance kit for range X", "Z", 145, "48 hours", 120],
            ["GZ-0310", "Maintenance kit for range Y", "Z", 165, "48 hours", 75],
            ["GS-1000", "Mechanical seal set", "Spare part", 89, "48 hours", 300],
        ],
    },
    "Purchasing/Suppliers.xlsx": {
        "Suppliers": [
            ["Supplier", "Supplies", "Contact", "Phone", "Payment terms"],
            ["Metalix", "Stainless steel casings", "Julie Roche", "+33 4 72 00 11 22", "60 days"],
            ["ElecMoteurs", "Electric motors", "Hugo Petit", "+33 4 78 55 66 77", "45 days end of month"],
            ["JointTech", "Seals and gaskets", "Nadia Benali", "+33 1 44 33 22 11", "30 days"],
            ["CartonPlus", "Packaging", "Marc Leroy", "+33 4 72 99 88 77", "30 days"],
        ],
    },
}

TEXT = {
    "IT/IT security policy.md": """# IT security policy

## Passwords
Passwords must have at least 12 characters and are changed every 12 months. Never reuse a password from a
personal account. Use the company password manager (Bitwarden).

## Two-factor authentication
Two-factor authentication is mandatory for e-mail, the ERP and the VPN.

## Working outside the office
Always connect through the company VPN on public Wi-Fi networks. USB keys from outside the company are forbidden.

## Lost or stolen equipment
Report the loss or theft of a laptop or phone to IT (it@durand-industries.example, extension 404) immediately,
even outside office hours, so that the device can be locked remotely.

## Phishing
Forward suspicious e-mails to phishing@durand-industries.example and do not click on links.
""",
    "HR/Onboarding guide.md": """# Onboarding guide

## Your first day
Arrive at 9:00 at reception. Your manager welcomes you and gives you your access badge, your laptop and your
safety shoes if you work in the workshop.

## Accounts
Your e-mail and ERP accounts are created by IT before your arrival. Your temporary password is given on paper by
your manager.

## Mentor
Each new employee is paired with a mentor from their team for the first 3 months.

## Training
The safety training (2 hours) is mandatory during the first week. The ERP training takes place on the first
Tuesday of every month.
""",
    "General/Office information.md": """# Office information

Durand Industries, 12 rue de l'Industrie, 69007 Lyon.

Reception is open from 8:30 to 17:30, Monday to Friday. Parcels are received at the goods entrance until 16:00.

Parking: employees park in the south car park; the north car park is reserved for visitors and deliveries.

The guest Wi-Fi network is DURAND-GUEST; its password is changed every Monday and displayed at reception.

The canteen is open from 11:45 to 13:45. Meal vouchers are not provided since the canteen is subsidised.
""",
    "General/Management meeting notes 2026-11.txt": """Management meeting - 18 November 2026

Present: CEO, CFO, sales director, plant manager, HR manager.

Decisions:
- Price increase of 4% on ranges X and Y from 1 January 2027; range Z prices unchanged.
- The new CRM (Salesforce) will be rolled out in March 2027; sales staff training in February.
- The year-end bonus will be paid with the December salary.
- The company will close between 24 December and 2 January; the workshop restarts on 4 January.

Next meeting: 16 December 2026.
""",
    "HR/Company vehicle policy.txt": """Company vehicle policy

Company cars are assigned to sales staff and technicians who drive more than 15,000 km a year for work.
Each car comes with a fuel card that may only be used for the company car. Fuel for weekends and holidays is
paid by the employee above 300 km per month of private use.

In case of an accident, fill in the joint accident report on the spot and send it to the fleet manager within
5 days. Traffic fines are the driver's responsibility.
""",
}


def build(target: Path) -> list[Path]:
    """Writes every document into `target` and returns their paths."""
    import docx
    import openpyxl
    import pymupdf

    paths = []
    for rel, pages in PDF.items():
        doc = pymupdf.open()
        for text in pages:
            page = doc.new_page()
            page.insert_textbox(pymupdf.Rect(60, 60, 540, 800), text, fontsize=10.5)
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        doc.save(p)
        paths.append(p)
    for rel, blocks in DOCX.items():
        d = docx.Document()
        for kind, text in blocks:
            d.add_heading(text, level=1) if kind == "h" else d.add_paragraph(text)
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        d.save(buf)
        p.write_bytes(buf.getvalue())
        paths.append(p)
    for rel, sheets in XLSX.items():
        wb = openpyxl.Workbook()
        wb.remove(wb.active)
        for name, rows in sheets.items():
            ws = wb.create_sheet(name)
            for row in rows:
                ws.append(row)
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        wb.save(p)
        paths.append(p)
    for rel, text in TEXT.items():
        p = target / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        paths.append(p)
    return paths

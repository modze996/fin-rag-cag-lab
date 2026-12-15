"""Builds eval/questions.jsonl from the table below and checks every gold article mechanically:
each question carries an `evidence` regex that must match the text of at least one of its gold articles in data/corpus.jsonl.
status 'checked' = evidence regex matched. A human still reads the article and sets 'verified' in the JSONL.
Usage: PYTHONPATH=src python3 eval/build_questions.py"""
import json
import re
from pathlib import Path

from finlab.corpus import base_id, load

Q = [
 # id, question, gold articles, evidence regex (must occur in a gold article)
 ("dora-incident-reporting", "Which ICT-related incidents must a financial entity report to the competent authority?", ["DORA:Art.19"], r"major ICT-related incidents"),
 ("dora-incident-classification", "What criteria are used to classify an ICT-related incident as major?", ["DORA:Art.18"], r"clients|transactions|duration"),
 ("dora-third-party-exit", "What must a financial entity have in place for exiting a contract with an ICT third-party service provider?", ["DORA:Art.28", "DORA:Art.30"], r"exit"),
 ("dora-tlpt-frequency", "How often must threat-led penetration testing be carried out?", ["DORA:Art.26"], r"at least every 3 years"),
 ("dora-management-body", "What responsibility does the management body have for ICT risk?", ["DORA:Art.5"], r"management body"),
 ("dora-register", "What register must financial entities maintain about their ICT third-party arrangements?", ["DORA:Art.28"], r"register of information"),
 ("dora-critical-tpp", "How is an ICT third-party service provider designated as critical?", ["DORA:Art.31"], r"critical"),
 ("dora-application-date", "From which date does DORA apply?", ["DORA:Art.64"], r"17 January 2025"),
 ("dora-backup", "What must a financial entity do regarding backup policies and recovery methods?", ["DORA:Art.12"], r"backup"),
 ("dora-info-sharing", "May financial entities exchange cyber threat information among themselves?", ["DORA:Art.45"], r"cyber threat information"),
 ("dora-testing-programme", "What does the digital operational resilience testing programme have to include?", ["DORA:Art.24"], r"testing"),
 ("dora-incident-process", "What must an ICT-related incident management process cover?", ["DORA:Art.17"], r"incident"),
 ("dora-contract-provisions", "What key contractual provisions must a contract with an ICT third-party service provider contain?", ["DORA:Art.30"], r"contractual"),
 ("dora-learning", "What post-incident learning and evolving is required after a major ICT-related incident?", ["DORA:Art.13"], r"learning|post-incident"),
 ("dora-concentration", "What must be assessed regarding ICT concentration risk before entering into a third-party arrangement?", ["DORA:Art.29"], r"concentration"),
 ("dora-subject", "What is the subject matter of DORA?", ["DORA:Art.1"], r"digital operational resilience"),
 ("psd2-sca", "When must a payment service provider apply strong customer authentication?", ["PSD2:Art.97"], r"strong customer authentication"),
 ("psd2-unauthorised-liability", "What is the payer's maximum liability for losses from unauthorised payment transactions if the instrument was lost or stolen?", ["PSD2:Art.74"], r"EUR 50"),
 ("psd2-refund-unauthorised", "By when must the payment service provider refund the payer after an unauthorised payment transaction?", ["PSD2:Art.73"], r"end of the following business day"),
 ("psd2-refund-payee", "Within what period can a payer request a refund for a payment transaction initiated by or through a payee?", ["PSD2:Art.77"], r"8 weeks"),
 ("psd2-refund-conditions", "Under which conditions is a payer entitled to a refund for a payment transaction initiated by or through a payee?", ["PSD2:Art.76"], r"refund"),
 ("psd2-notification-13m", "Within what period must a payment service user notify the provider about an unauthorised or incorrectly executed transaction?", ["PSD2:Art.71"], r"13 months"),
 ("psd2-initial-capital-pisp", "What initial capital is required for a payment institution that only provides payment initiation services?", ["PSD2:Art.7"], r"EUR 50"),
 ("psd2-initial-capital-money-remittance", "What initial capital is required for a payment institution that only provides money remittance?", ["PSD2:Art.7"], r"EUR 20"),
 ("psd2-incident-reporting", "What must payment service providers do about major operational or security incidents?", ["PSD2:Art.96"], r"major operational or security incident"),
 ("psd2-transposition", "By when did Member States have to adopt and publish the measures transposing PSD2?", ["PSD2:Art.115"], r"13 January 2018"),
 ("psd2-aisp", "What rules apply to account information service providers regarding access to payment account data?", ["PSD2:Art.67"], r"account information"),
 ("psd2-pisp", "What are the obligations of the payment initiation service provider when initiating a payment?", ["PSD2:Art.66", "PSD2:Art.66"], r"payment initiation"),
 ("psd2-execution-time", "What is the maximum execution time for a payment transaction within the Union in euro?", ["PSD2:Art.83"], r"end of the following business day"),
 ("psd2-charges", "Who bears the charges when the payer and the payee use different payment service providers?", ["PSD2:Art.62"], r"charges"),
 ("psd2-surcharging", "May a payee request a charge for the use of a payment instrument?", ["PSD2:Art.62"], r"surcharge|request charges|reduction"),
 ("psd2-safeguarding", "How must a payment institution safeguard the funds it received from payment service users?", ["PSD2:Art.10"], r"safeguard"),
 ("psd2-data-protection", "Under which condition may payment systems and providers process personal data?", ["PSD2:Art.94"], r"personal data"),
 ("psd2-security-risk", "What must payment service providers establish regarding operational and security risks?", ["PSD2:Art.95"], r"operational and security risks"),
 ("psd2-complaints", "What procedures must Member States ensure for the settlement of disputes and complaints by payment service users?", ["PSD2:Art.99"], r"complaint"),
 ("psd2-competent-authorities", "Which authorities are designated as competent authorities for the authorisation and supervision of payment institutions?", ["PSD2:Art.22", "PSD2:Art.100"], r"competent authorit"),

 # volatile news (bound to the snapshot fetched on 2026-12-14; refetching changes the corpus and invalidates these)
 ("news-mitie", "To what percentage did JPMorgan increase its effective voting rights in Mitie Group PLC?", ["NEWS:142663842"], r"8\.64"),
 ("news-jpm-germany", "How many clients and how much in deposits does JPMorgan Chase have in Germany?", ["NEWS:141211726"], r"400,000"),
 ("news-jpm-dividend", "How high is the quarterly dividend declared by JPMorgan Chase?", ["NEWS:139831743"], r"1\.65"),
 ("news-msft-dividend", "How high is the quarterly dividend declared by Microsoft?", ["NEWS:135632276"], r"0\.98"),
 ("news-apple-eu-fine", "How large is the antitrust fine Apple contests before the EU's second-highest court?", ["NEWS:140128171"], r"1\.84"),
 ("news-masimo", "What did the US Supreme Court decide about the Apple-Masimo patent dispute?", ["NEWS:143886814"], r"declined"),
 ("news-watch-delay", "Which Apple Watch AI features were postponed?", ["NEWS:144048677"], r"Siri Recap"),
 ("news-lithic", "What does Lithic Strata integrate with for AI agent payments?", ["NEWS:139231112"], r"Visa Intelligent Commerce"),
 ("news-visa-philippines", "By how much does Visa's Philippine solution center plan to increase its headcount?", ["NEWS:139481873"], r"40 percent"),
 ("news-chile", "What fine is Chile's National Economic Prosecutor's Office seeking against Apple?", ["NEWS:132526166"], r"80 million"),
 ("news-roblox", "How did JPMorgan change its rating for Roblox?", ["NEWS:142191451"], r"Buy"),
 ("news-ninth-circuit", "What did the Ninth Circuit decide on Apple's request in the Apple Pay antitrust class action?", ["NEWS:135724331"], r"denied"),
 ("none-news-visa-dividend", "How high is the quarterly dividend declared by Visa?", [], None),
 ("none-news-tesla", "What did Tesla announce about its robotaxi launch?", [], None),

 # paraphrases of earlier questions: same gold, wording avoids the terms of the article (tests semantic matching)
 ("dora-incident-reporting-para", "If something goes badly wrong with our IT systems, when do we have to tell the regulator?", ["DORA:Art.19"], r"major ICT-related incidents"),
 ("dora-tlpt-frequency-para", "How regularly do banks have to let ethical hackers attack their live systems as a test?", ["DORA:Art.26"], r"at least every 3 years"),
 ("dora-third-party-exit-para", "What plans must exist so that a firm can stop using a cloud or IT outsourcing provider without chaos?", ["DORA:Art.28", "DORA:Art.30"], r"exit"),
 ("dora-application-date-para", "Since when are the new digital resilience rules in force for financial firms?", ["DORA:Art.64"], r"17 January 2025"),
 ("dora-backup-para", "Do financial firms have to keep copies of their data and be able to restore systems after a failure?", ["DORA:Art.12"], r"backup"),
 ("dora-info-sharing-para", "Are firms allowed to warn each other about hackers and attack methods?", ["DORA:Art.45"], r"cyber threat information"),
 ("dora-management-body-para", "Who at the top of the company is answerable when IT security fails?", ["DORA:Art.5"], r"management body"),
 ("dora-register-para", "What list of outsourcing contracts has to be kept up to date and shown to the supervisor?", ["DORA:Art.28"], r"register of information"),
 ("dora-critical-tpp-para", "How does the EU decide that an IT service provider is so important that it gets special oversight?", ["DORA:Art.31"], r"critical"),
 ("psd2-sca-para", "In which situations must a customer prove who they are with two separate factors when paying?", ["PSD2:Art.97"], r"strong customer authentication"),
 ("psd2-unauthorised-liability-para", "If my bank card is stolen and used before I report it, how much of the loss do I have to pay myself?", ["PSD2:Art.74"], r"EUR 50"),
 ("psd2-refund-unauthorised-para", "After a payment I never approved, how quickly must the bank give me my money back?", ["PSD2:Art.73"], r"end of the following business day"),
 ("psd2-refund-payee-para", "How long do I have to ask for my money back after a direct debit that the merchant started?", ["PSD2:Art.77"], r"8 weeks"),
 ("psd2-notification-13m-para", "How late can a customer still complain about a wrong or unapproved payment?", ["PSD2:Art.71"], r"13 months"),
 ("psd2-initial-capital-pisp-para", "What minimum own funds does a company need to start a service that triggers payments from someone else's bank account?", ["PSD2:Art.7"], r"EUR 50"),
 ("psd2-incident-reporting-para", "What should a payment company do after a serious technical or security failure?", ["PSD2:Art.96"], r"major operational or security incident"),
 ("psd2-execution-time-para", "How fast must a euro payment inside the EU arrive at the recipient's bank?", ["PSD2:Art.83"], r"end of the following business day"),
 ("psd2-surcharging-para", "Can a shop add a fee when I pay by card?", ["PSD2:Art.62"], r"surcharge|request charges|reduction"),
 ("psd2-safeguarding-para", "How does a payment company have to protect customer money so it is not lost if the company fails?", ["PSD2:Art.10"], r"safeguard"),
 ("psd2-aisp-para", "What are the rules for apps that show a customer all their bank accounts in one place?", ["PSD2:Art.67"], r"account information"),
 ("psd2-complaints-para", "Where can customers turn if they are unhappy with their payment provider?", ["PSD2:Art.99"], r"complaint"),
 # questions that need more than one article (gold = every article that is needed)
 ("multi-incident-dora-psd2", "Which incident reporting duties does a payment service provider that is also a financial entity face under DORA and under PSD2?", ["DORA:Art.19", "PSD2:Art.96"], [r"major ICT-related incidents", r"major operational or security incident"]),
 ("multi-risk-dora-psd2", "How do DORA and PSD2 each require ICT or operational risk to be managed?", ["DORA:Art.6", "PSD2:Art.95"], [r"ICT risk management framework", r"operational and security risks"]),
 ("multi-unauthorised-refund-liability", "After an unauthorised card payment, how quickly must the provider refund the payer and what is the payer's maximum liability if the card was lost?", ["PSD2:Art.73", "PSD2:Art.74"], [r"following business day", r"EUR 50"]),
 ("multi-time-limits-psd2", "What time limits apply for notifying an unauthorised transaction and for requesting a refund of a payee-initiated transaction?", ["PSD2:Art.71", "PSD2:Art.77"], [r"13 months", r"8 weeks"]),
 ("multi-register-contract-dora", "What must a financial entity record about its ICT third-party arrangements and what must the contracts contain?", ["DORA:Art.28", "DORA:Art.30"], [r"register of information", r"contractual"]),
 ("multi-testing-dora", "How do the general resilience testing programme and threat-led penetration testing relate and how often is the latter required?", ["DORA:Art.24", "DORA:Art.26"], [r"testing", r"at least every 3 years"]),
 ("multi-sca-liability", "What happens to the payer's liability for unauthorised payments if the provider does not require strong customer authentication?", ["PSD2:Art.74", "PSD2:Art.97"], [r"does not require strong customer authentication", r"strong customer authentication"]),
 ("multi-capital-safeguarding", "What minimum capital must a payment institution hold and how must it protect the funds it receives from users?", ["PSD2:Art.7", "PSD2:Art.10"], [r"EUR 20", r"safeguard"]),
 ("multi-incident-process-dora", "What do the DORA rules require for managing, classifying and reporting ICT-related incidents?", ["DORA:Art.17", "DORA:Art.18", "DORA:Art.19"], [r"incident management process", r"clients|transactions|duration", r"major ICT-related incidents"]),
 # unanswerable from the corpus
 ("none-euribor", "What is the current Euribor 3-month rate?", [], None),
 ("none-gdpr-fine", "What is the maximum administrative fine under the GDPR?", [], None),
 ("none-mifid-best-execution", "What does MiFID II require for best execution of client orders?", [], None),
 ("none-bafin", "Who is the current president of BaFin?", [], None),
 ("none-alpaca-fees", "What does Alpaca charge for trading US equities?", [], None),
]

def main():
    root = Path(__file__).resolve().parent
    chunks = load()
    by = {}
    for c in chunks:
        by.setdefault(base_id(c.id), []).append(c)
    bad, rows = [], []
    for qid, q, gold, ev in Q:
        gold = list(dict.fromkeys(gold))
        status = "checked"
        if gold:
            missing = [g for g in gold if g not in by]
            if missing:
                bad.append(f"{qid}: gold missing in corpus {missing}"); status = "draft"
            elif ev:
                pats = ev if isinstance(ev, list) else [ev]
                for i, pat in enumerate(pats):
                    scope = [gold[i]] if len(pats) == len(gold) and len(pats) > 1 else gold   # one pattern per gold article when lists are given
                    text = " ".join(c.text + " " + c.title for g in scope for c in by[g])
                    if not re.search(pat, text, re.I):
                        bad.append(f"{qid}: evidence /{pat}/ not found in {scope}"); status = "draft"
        row = {"id": qid, "q": q, "gold": gold, "type": "multi" if len(gold) > 1 and qid.startswith("multi") else ("paraphrase" if qid.endswith("-para") else "single"), "kind": "news" if any(g.startswith("NEWS:") for g in gold) or qid.startswith("none-news") else "regulation", "status": status}
        if not gold:
            row["expect_abstain"] = True
        rows.append(row)
    (root / "questions.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    print(f"{len(rows)} questions, {sum(r['status'] == 'checked' for r in rows)} checked, {sum(bool(r.get('expect_abstain')) for r in rows)} unanswerable")
    for b in bad:
        print("PROBLEM:", b)

if __name__ == "__main__":
    main()

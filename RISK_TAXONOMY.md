# Risk Taxonomy

Defined by [`app/risk_schema.json`](./app/risk_schema.json) (`AIRiskExtractionV5`). Every extracted risk is validated against the enums below before being persisted.

## Primary: 7-Domain AI Risk Taxonomy

The `risk.domains` field must be one of:

1. **Discrimination & Toxicity** — bias, fairness, harmful outputs, stereotyping
2. **Privacy & Security** — data leakage, PII exposure, model/system compromise
3. **Misinformation** — hallucinations, false claims, fabricated content
4. **Malicious Actors** — misuse, prompt injection, jailbreaks, weaponization
5. **Human-Computer Interaction** — over-reliance, automation bias, UX harms
6. **Socioeconomic & Environmental** — labor impact, inequality, ecological cost
7. **AI System Safety, Failures, & Limitations** — alignment failures, robustness, unsafe autonomy

## Secondary dimensions

### `risk.primary_risk` (business-risk category)
- Technical Risks
- Operational Risks
- Business Risks

### `risk.secondary_risks` (specific type within the primary)
- Security Risk
- Privacy Risk
- Technical/Performance Risk
- Data Risk
- Compliance/Regulatory Risk
- Legal/Liability Risk
- Third-Party/Vendor Risk
- Business/Financial Risk
- Reputational Risk
- Ethical Risk
- Strategic Risk

### `risk.intent`
- Malicious
- Accidental
- Systemic
- Unknown

### `risk.sector`
- Public
- Private
- Non-Profit

`risk.industry` is a free-form string (≥3 chars) scoped within the chosen sector.

## Related signals
- `controls[]` — linked control references with a 0–1 score
- `justification.self_assessment` — 0–100 confidence score with component breakdown (context clarity, keyword match, tagging accuracy, evidence strength)

Taxonomy keyword hints used during routing and normalization live in [`app/config/taxonomy_keywords.json`](./app/config/taxonomy_keywords.json).

# Card glossary

The seven-slot sample (December 1 backpack) lives in [inventory.csv](../../../../phone/datasets/cards/inventory.csv); it is not a current inventory and a blank means unknown. Wiki facts are not ownership records and describe card types, not copies. Slot tables from the earlier version of this file were removed as history.

- No saved response established leader, active skill, team skill or series for the six sample cards. Do not infer an effect from a card name (for example a shield from 光盾守衛). Do not file slot 1 under 蒼壁 or 蒼璧 until the name has an answer.
- When source and image disagree, keep them separate. Never use a wiki value to resolve an unreadable portrait or a team change.

## Update procedure

Run `glossary.py` on the export of a single scan. It looks up only agreed or user-answered names and lists unresolved slots. Use the card page with `action=parse`, the exact full form name, `prop=wikitext` and `prop=text` on the **same page**, and keep both responses in the run cache. If the layout does not parse, review the cached source and cite it instead of publishing a partial effect. A missing team-skill section means unknown. A variant, a redirect to a different name or a conflicting number needs review; never apply another form's skills.

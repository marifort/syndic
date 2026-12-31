# Publishing these articles on LinkedIn

LinkedIn does not draw a Mermaid diagram. Each figure in [ARTICLES.md](../ARTICLES.md) is already a PNG in [figures](./figures). Open the matching HTML file in [this folder](./index.html), paste the words, then upload the PNG on the line where the diagram belongs.

The cover is a different picture. It is the banner above the title. A diagram is a body image. It sits between two paragraphs.

Publish from a desktop browser. The article editor is not in the LinkedIn phone app.

## The fourteen articles

Publish the main article first, then the thirteen that follow. The twelfth and thirteenth are optional binding articles (DPoP and step-up). They describe `examples/dpop-mcp/` and `examples/step-up-record/`, which are not part of the default review script. The ninth and the tenth are the January pair: one call on the Ask screen, then where that sequence stops and what the auditor keeps. The eleventh is the Record screen: the wait, Approve, Deny, and Replay.

## Scheduled

These six articles are scheduled on LinkedIn. After each one is up, put its URL in [urls.json](./urls.json). DPoP follows the stops article. Step-up follows DPoP and Record hops.

| Date | Article |
|---|---|
| Tuesday 12 January 2027 | [approve.html](./approve.html) — The agent proposes, a person approves |
| Monday 18 January 2027 | [hops.html](./hops.html) — One call on the Ask screen |
| Thursday 21 January 2027 | [stops.html](./stops.html) — Where the sequence stops |
| Monday 25 January 2027 | [record-hops.html](./record-hops.html) — One write on the Record screen |
| Thursday 28 January 2027 | [binding.html](./binding.html) — Binding the exchanged token: DPoP on POST /mcp |
| Monday 1 February 2027 | [step-up.html](./step-up.html) — Binding the person on a write: a step-up stamp before Approve |

| Article | Paste this file | Cover, above the title | Diagrams, in the body |
|---|---|---|---|
| Main | [password.html](./password.html) | [header-password.jpg](../headers/header-password.jpg) | [password-concept.png](./figures/password-concept.png), [password-architecture.png](./figures/password-architecture.png), [password-one-question.png](./figures/password-one-question.png) |
| First | [two-names.html](./two-names.html) | [header-two-names.jpg](../headers/header-two-names.jpg) | [two-names.png](./figures/two-names.png) |
| Second | [rule.html](./rule.html) | [header-rule.jpg](../headers/header-rule.jpg) | [rule.png](./figures/rule.png) |
| Third | [question.html](./question.html) | [header-question.jpg](../headers/header-question.jpg) | [question.png](./figures/question.png) |
| Fourth | [record.html](./record.html) | [header-record.jpg](../headers/header-record.jpg) | [record.png](./figures/record.png) |
| Fifth | [image.html](./image.html) | [header-image.jpg](../headers/header-image.jpg) | [image.png](./figures/image.png) |
| Sixth | [entity.html](./entity.html) | [header-entity.jpg](../headers/header-entity.jpg) | [entity.png](./figures/entity.png) |
| Seventh | [owner.html](./owner.html) | [header-owner.jpg](../headers/header-owner.jpg) | [owner-split.png](./figures/owner-split.png), [owner-roles.png](./figures/owner-roles.png) |
| Eighth | [approve.html](./approve.html) | [header-approve.jpg](../headers/header-approve.jpg) | [approve-write.png](./figures/approve-write.png), [approve-chain.png](./figures/approve-chain.png) |
| Ninth | [hops.html](./hops.html) | [header-hops.jpg](../headers/header-hops.jpg) | [hops-verdict.png](./figures/hops-verdict.png), [hops-read.png](./figures/hops-read.png), [hops-lanes.png](./figures/hops-lanes.png), [hops-payroll.png](./figures/hops-payroll.png), [hops-vault.png](./figures/hops-vault.png), [login-okta.png](./figures/login-okta.png), [login-entra.png](./figures/login-entra.png) |
| Tenth | [stops.html](./stops.html) | [header-stops.jpg](../headers/header-stops.jpg) | [stops-walks.png](./figures/stops-walks.png), [stops-bob.png](./figures/stops-bob.png), [stops-bob-hops.png](./figures/stops-bob-hops.png), [stops-payroll.png](./figures/stops-payroll.png), [stops-payroll-hops.png](./figures/stops-payroll-hops.png), [stops-planner.png](./figures/stops-planner.png) |
| Eleventh | [record-hops.html](./record-hops.html) | [header-record-hops.jpg](../headers/header-record-hops.jpg) | [record-hops-pending.png](./figures/record-hops-pending.png), [record-hops-walk.png](./figures/record-hops-walk.png), [record-hops-open.png](./figures/record-hops-open.png), [record-hops-wait.png](./figures/record-hops-wait.png), [record-hops-approve.png](./figures/record-hops-approve.png), [record-hops-recorded.png](./figures/record-hops-recorded.png), [record-hops-vault.png](./figures/record-hops-vault.png), [record-hops-replay-open.png](./figures/record-hops-replay-open.png), [record-hops-replay-hops.png](./figures/record-hops-replay-hops.png), [record-hops-deny.png](./figures/record-hops-deny.png), [record-hops-deny-open.png](./figures/record-hops-deny-open.png), [record-hops-deny-hops.png](./figures/record-hops-deny-hops.png) |
| Twelfth | [binding.html](./binding.html) | [header-binding.jpg](../headers/header-binding.jpg) | [binding-bearer.png](./figures/binding-bearer.png), [binding-dpop.png](./figures/binding-dpop.png) |
| Thirteenth | [step-up.html](./step-up.html) | [header-step-up.jpg](../headers/header-step-up.jpg) | [step-up-today.png](./figures/step-up-today.png), [step-up-next.png](./figures/step-up-next.png), [step-up-prod.png](./figures/step-up-prod.png) |

The covers are 1280×720, which is the 16:9 shape LinkedIn crops to. LinkedIn's stated optimum is 1920×1080. These will not be cropped into a different shape.

## Paste one article

1. On the LinkedIn homepage, open the share box and click **Write article**.
2. Above the title, click **Upload from computer** and choose that article's header jpg. That upload is only the banner. It does not appear in the middle of the text.
3. Paste the title into the **Title** field. The title is the heading at the top of the HTML file.
4. Open the HTML file in a browser. Click **Select article text**, then copy.
5. Click **Write here** and paste.

Bold, lists, and the repository link come through with the paste. The picture does not. A yellow line comes through instead. It reads `Insert image: password-concept.png`, or the name of whichever figure belongs there.

LinkedIn cannot insert a table. The three invoice checks in the rule article are a numbered list in the paste file for that reason.

Names of the other articles come through as links to that section of `ARTICLES.md` on GitHub, so they work before anything is published. Copy from the HTML file in a browser, never from the rendered `ARTICLES.md` or the IDE preview. Those give bare `#rule` links, and LinkedIn turns them into addresses that do not exist.

After an article is published, put its LinkedIn URL in [urls.json](./urls.json) under its id, run `python3 docs/linkedin/build_articles.py`, and paste again. The links then point at LinkedIn. Or edit them in the editor: select the name, click the **Link** icon, and paste the URL.

## Put a diagram in the middle of the text

The picture is inserted where the cursor is. Place the cursor first, then upload. If you upload before you place the cursor, the picture lands at the last place you clicked, often at the end.

Do this once for every yellow line. The main article has three. The seventh, the eighth, and the twelfth have two. The ninth has seven. The tenth has six. The eleventh has twelve. The thirteenth has three. Each of the others has one.

1. Click into the line that says `Insert image:` and the file name.
2. Delete that whole line. The cursor stays on the empty line between the paragraph above and the paragraph below.
3. In the toolbar at the top of the article, next to your name, click the **Media** icon.
4. Upload the PNG with that file name from `docs/linkedin/figures`, or drag the file into the upload box.
5. The picture appears on that empty line. The paragraph that introduced it stays above. The paragraph that follows it stays below.

Leave the caption blank. The sentence before the picture already says what it shows. Hover the picture and choose the large size, so the words in the boxes stay readable. If it lands in the wrong place, hover it, remove it, click the empty line again, and upload it again.

Two of the figures are wider than the others: `password-architecture.png` and `image.png`. They use the same upload step. On a phone the column is narrow, so those two are easier to read on a computer, or with the phone turned sideways. The other figures are a single column and stay readable in the article width.

The ninth and the tenth also carry screenshots of the Ask screen. The eleventh carries screenshots of the Record screen. Those pictures are wide. Hover each one and choose the large size, so the headline, the lanes, and the hop captions stay readable. `login-okta.png` and `login-entra.png` are the same page with Login in place of the person menu.

Do not put these PNGs in the cover slot. The cover stays the header jpg.

In-article pictures may be PNG, JPEG, or WEBP. These diagrams are PNG.

## Before you publish

Open **Manage**, then **Preview**. Read past each picture and check that the sentence above it and the sentence below it are the ones that were there in the HTML file.

Then click **Next**, and **Publish**. You can edit the article after it is up, which is how you add the links between the twelve.

## Rebuild after the draft changes

From the repository root:

```bash
python3 docs/linkedin/build_articles.py
npx -y @mermaid-js/mermaid-cli@12.2.0 \
  -c docs/linkedin/mermaid.config.json \
  -p docs/linkedin/puppeteer.json \
  -i docs/linkedin/figures/password-concept.mmd \
  -o docs/linkedin/figures/password-concept.png \
  -b white -s 2
```

Repeat the `mmdc` command for each `.mmd` file in `docs/linkedin/figures`. `puppeteer.json` points at Chrome on this Mac. The article wording stays in `docs/ARTICLES.md`. The script only changes the shape LinkedIn can accept.

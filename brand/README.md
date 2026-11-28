# Citizienshares.com identity

![Citizienshares.com wordmark](wordmark.svg)

Two neighboring gables form a shared doorway. Each home has its own roof, and both are needed to complete the arch.

## Logo

Use the [wordmark](wordmark.svg) in the page header and on printed material. Its warm paper background keeps the name legible against light and dark surfaces. Allow at least 175 CSS pixels of width. The lettering is outlined, so the logo renders without a font download.

Use the [standalone mark](mark.svg) for an avatar, favicon, or compact navigation. Place it on paper or white. Keep the square view box intact, use at least 16 CSS pixels of width, and leave one quarter of the mark's width clear on all sides. Give a home link the accessible name “Citizienshares.com home”. Use empty image alt text when the adjacent text already names the platform.

## Color and type

| Color | Hex | Use | Contrast against paper |
| --- | --- | --- | --- |
| Pine | `#194D43` | Logo, headings, primary actions | 8.75∶1 |
| Ink | `#1D302C` | Body text and amounts | 12.64∶1 |
| Paper | `#F8F4E9` | Page and wordmark background | — |
| Muted pine | `#395B50` | Secondary text and dates | 6.86∶1 |
| Fired clay | `#A3462D` | Focus rings and items needing attention | 5.50∶1 |

The [stylesheet](identity.css) scopes the palette and typography to `.cs-theme`. Apply that class to the page container, `.cs-button` to the primary action, and `.cs-amount` to funding figures. Use sentence case for labels. The type stack uses locally available DM Sans or the reader's system sans serif. The wordmark uses [DM Sans](https://github.com/google/fonts/tree/main/ofl/dmsans).

## Voice

For a fictional Riverbend village shop, lead with “Review the Riverbend investment offer”. Give its optional charitable appeal a separate action, “Donate to Riverbend’s community pantry”. Both labels make sense when a screen reader reads them on their own.

Date each update and name the recipient. For example, “On 12 May, residents had subscribed €8,000 for shop shares. Riverbend Shop Cooperative had issued €6,000 of those shares. Riverbend Pantry Association had received €420 in donations.” Describe investment risks in plain language before residents commit.

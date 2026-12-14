# Analyst exploration journeys

An analyst who spots a move in a dashboard should be able to follow the question through existing Workspace widgets. Today Explore lets the analyst reshape the selected data and visit two research views. The next step is to choose a different, compatible analysis for the same instrument, follow another lead, and return without rebuilding the original view.

## What Bloomberg demonstrates

Bloomberg's [Terminal guide, pages 13 to 18](https://data.bloomberglp.com/professional/sites/10/Getting-Started-Guide-for-Students-English.pdf#page=13) describes loading a security, finding related functions and applying a compatible function to the loaded security. Its [Launchpad guide, pages 13 and 14](https://library.iima.ac.in/public/download/bloomberg/launchpad.pdf#page=13) shows how a security group connects a monitor, chart and news panel. Changing the selection in the monitor updates the linked panels.

These are two different analyst intentions. **Follow** keeps selected views synchronized as the analyst scans a list. **Branch** keeps one question open while the analyst investigates another. The labels, branching history and personal replay below are QOpenBB proposals. The Bloomberg guides are references for interaction patterns.

## First acceptance journey

1. Select MSFT in Market Monitor Equities. Link Historical and Company News, then open a separate investigation of MSFT.
2. In that investigation, choose Income, select annual revenue and open its chart. Confirm the fiscal periods and units. A price window cannot determine the fiscal basis.
3. Return to Income and open Ratios as a second branch. Revisit the revenue chart without reconstructing its filters.
4. Switch the linked monitor to AAPL. The linked views follow AAPL. Both independent MSFT branches retain MSFT.
5. Save the investigation as a personal copy, return to the original dashboard and reopen the saved investigation in a fresh session.

Also test DFII10 in Macro. A FRED series identifier cannot stand in for an equity listing. A comparison with an equity must identify that listing explicitly.

## Boundary candidates

- Extend [Explore and its reversible handoff](../market-monitor-exploration/requirements.md#4-explore-a-connection). Reuse the installed widgets, chart editor, grouping, permissions and personal copies.
- Keep provider acquisition, financial formulas, chart rendering and dashboard ownership with the existing features. The [financial dashboard standard](../../steering/financial-dashboards.md) governs evidence and comparisons.
- Preserve the [Workspace experience](../../steering/workspace-experience.md). Completion of unrelated [renderer work](../../../docs/echarts-status.md) is independent of this journey.

## Baseline on 14 December 2026

The local catalog exposed 70 entries. In Workspace revision `d6110f7`, `terminalpro/src/lib/exploration/research.ts` lists Research chart and Dated evidence. `ExploreResearch.tsx` allows one subsequent visit and then stops. The [existing acceptance record](../market-monitor-exploration/tasks.md) covers the original journey. Catalog presence alone does not establish that a widget can inherit a selection or open another analysis.

## Existing Workspace capabilities

The Widget Library already searches installed definitions and adds widgets to a dashboard. Parameter groups already link compatible inputs. Explore already supports a temporary editor, selection inspection and personal replay. This specification connects those capabilities so the analyst can open a destination without editing the dashboard, retain sibling investigations and return to the same observation. Duplicating a dashboard alone does not retain the path between questions.

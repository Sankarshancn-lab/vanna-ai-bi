# MetricLoom BI - Product Design System

## Product Identity

- Product: MetricLoom BI

- Tagline: From Data to Decisions

- Category: AI-powered Business Intelligence

- Design language: Premium enterprise SaaS

- Default theme: Dark

- Alternative theme: Light

## Technology

- React

- TypeScript

- Vite

- Shared CSS tokens and component styles

- Lucide Icons

- Recharts

- FastAPI

- Existing Vanna AI backend

## Dark Theme

| Token | Value |
|---|---|

| background | #0B1220 |
| sidebar | #101929 |
| surface | #141F31 |
| primary | #4F46E5 |
| secondary | #818CF8 |
| success | #6EE7B7 |
| danger | #FDA4AF |
| warning | #F59E0B |
| text-primary | #F1F5F9 |
| text-secondary | #A5B4C8 |
| border | #34445C |

## Light Theme

| Token | Value |
|---|---|

| background | #F4F6FA |
| sidebar | #FFFFFF |
| surface | #FFFFFF |
| primary | #4F46E5 |
| secondary | #4F46E5 |
| success | #047857 |
| danger | #BE123C |
| warning | #B45309 |
| text-primary | #17243A |
| text-secondary | #4B5C72 |
| border | #CDD7E4 |

## Layout

- Adaptive KPI and chart grids appropriate to available workspace width.

- Sidebar width: 244px.

- Collapsed sidebar width: 76px.

- Desktop header minimum height: 70px; navigation becomes a labeled disclosure at 820px and below.

- Card radius: 12px.

- Consistent spacing based on 4px increments.

- Inter typography with system font fallback.

## Interaction Standards

- Synchronized business filters.

- Interactive charts and drill-downs.

- Searchable and sortable data tables.

- Loading skeletons.

- Meaningful empty states.

- Clear error messages.

- Keyboard-accessible controls.

- Reduced-motion support.

- WCAG AA accessibility target.

## Visualization Standards

- Consistent chart typography and colours.

- Business-friendly tooltips.

- Explicit metric units.

- Appropriate numerical precision.

- Clear date ranges.

- No misleading axes.

- No fabricated business figures.

- Accessible chart alternatives.

- Visible result truncation warnings.

## AI Analyst Standards

- Natural-language business questions.

- Transparent generated SQL.

- Database-grounded answers.

- Automatic visualization selection.

- Query execution metadata.

- Result exports.

- Graceful error recovery.

- Explicit uncertainty when necessary.

## Engineering Constraints

- Preserve the existing Vanna AI backend.

- Preserve the existing SQL security layer.

- Preserve all existing automated tests.

- Avoid unnecessary dependency upgrades.

- Never hardcode business metrics.

- Never bypass SQL validation.

- Keep frontend and backend responsibilities separate.

## Acceptance Criteria

- Consistent dark and light themes.

- Responsive application layouts.

- Accessible interactive components.

- Reusable design tokens.

- Professional chart presentation.

- No regression in existing backend functionality.

## M7 implementation notes

The local PNG brand mark is rendered with live text in the sidebar and login screen and used as the favicon. Theme preferences survive reload when browser storage is available. See m7_ui_acceptance.md for the tested browser scope and outstanding acceptance.

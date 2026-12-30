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

- Tailwind CSS

- shadcn/ui

- Lucide Icons

- Plotly.js

- FastAPI

- Existing Vanna AI backend



## Dark Theme



| Token | Value |

|---|---|

| background | #0B1120 |

| sidebar | #0F172A |

| surface | #111C2E |

| primary | #6366F1 |

| secondary | #38BDF8 |

| success | #10B981 |

| danger | #F43F5E |

| warning | #F59E0B |

| text-primary | #F8FAFC |

| text-secondary | #94A3B8 |

| border | #243247 |



## Light Theme



| Token | Value |

|---|---|

| background | #F8FAFC |

| sidebar | #FFFFFF |

| surface | #FFFFFF |

| primary | #4F46E5 |

| secondary | #0284C7 |

| success | #047857 |

| danger | #BE123C |

| warning | #B45309 |

| text-primary | #0F172A |

| text-secondary | #475569 |

| border | #E2E8F0 |



## Layout



- Responsive 12-column dashboard grid.

- Sidebar width: 248px.

- Collapsed sidebar width: 72px.

- Header height: 64px.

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

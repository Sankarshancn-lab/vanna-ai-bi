# MetricLoom BI - Navigation Architecture



## Application Routes



| Route | Page |

|---|---|

| / | Executive Overview |

| /analyst | AI Data Analyst |

| /intelligence/sales | Sales Intelligence |

| /intelligence/profitability | Profitability Intelligence |

| /intelligence/products | Product Intelligence |

| /intelligence/customers | Customer Intelligence |

| /intelligence/geography | Geographic Intelligence |

| /intelligence/operations | Operational Intelligence |

| /intelligence/predictive | Predictive Analytics |

| /reports | Report Studio |

| /data | Data Workspace |

| /history | Query History |

| /admin | Administration |

| /settings | Settings |

| /login | Authentication |



## Application Shell



- Collapsible sidebar navigation.

- Responsive main content area.

- Global search.

- Breadcrumb navigation.

- Theme switching.

- User account menu.

- Context-aware business filters.



## Navigation Principles



- Consistent navigation across all modules.

- Keyboard-accessible controls.

- Clear active page indicators.

- Responsive desktop and mobile layouts.

- Role-based access enforced by the backend.

- Meaningful loading and error states.

- No nonfunctional placeholder features.



## Data Interaction



- Shared dashboard filters.

- Explicit date ranges.

- Interactive drill-downs.

- Searchable and sortable tables.

- Exportable analytical results.

- Database-grounded business insights.



## Security



- Protected application routes.

- Server-side authorization.

- Existing read-only SQL security policy.

- No direct database access from the frontend.

- No credentials exposed to the browser.

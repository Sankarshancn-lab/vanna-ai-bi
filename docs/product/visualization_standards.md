# MetricLoom BI - Visualization Standards



## Objectives



- Deliver professional and interactive business visualizations.

- Support business decision-making.

- Preserve verified analytical calculations.

- Avoid hardcoded or fabricated business metrics.



## Visualization Technology



- Plotly.js for advanced visualizations.

- React and TypeScript for interactive components.

- Shared visualization design tokens.

- Responsive chart containers.

- Lazy loading for complex charts.



## Visualization Catalogue



| Chart | Purpose |

|---|---|

| KPI and Sparkline | Executive monitoring |

| Time Series | Revenue and profit trends |

| Choropleth Map | Geographic intelligence |

| Waterfall | Profit contribution |

| Quadrant Scatter | Product classification |

| Treemap | Product hierarchy |

| Pareto | Revenue concentration |

| RFM Matrix | Customer segmentation |

| Cohort Heatmap | Customer retention |

| Calendar Heatmap | Sales seasonality |

| Sankey | Business metric flows |

| Forecast | Predictive analytics |

| Anomaly Chart | Unusual performance |



## Interaction Standards



- Synchronized dashboard filters.

- Interactive hover tooltips.

- Chart selection and drill-down.

- Cross-filtering where appropriate.

- Zoom and reset controls.

- Fullscreen chart inspection.

- Compatible chart type switching.

- Accessible result tables.

- CSV and image exports.



## Automatic Chart Selection



| Data Structure | Visualization |

|---|---|

| Single numeric value | KPI |

| Date and numeric values | Line chart |

| Category and numeric values | Bar chart |

| Hierarchical categories | Treemap |

| Two quantitative variables | Scatter |

| Two dimensions and metric | Heatmap |

| Geographic identifiers | Map |

| Detailed records | Table |



## Data Integrity



- All business metrics originate from verified database queries.

- Distinguish unique orders from order lines.

- Calculate margins from aggregated revenue and profit.

- Display missing values and truncated results explicitly.

- Do not treat average discount as a monetary discount amount.

- Validate forecast models before presenting predictions.

- Label forecast uncertainty and simulation assumptions.

- Handle empty datasets and zero denominators safely.



## Performance Standards



- Avoid unnecessary chart rendering.

- Aggregate large datasets server-side.

- Cache repeated analytical requests safely.

- Limit excessive result sizes.

- Preserve existing SQL security restrictions.



## Acceptance Criteria



- Correct and reproducible business calculations.

- Consistent dark and light themes.

- Responsive chart rendering.

- Clear metric units and business-friendly labels.

- Accessible chart alternatives.

- Functional filters and interactions.

- No misleading visual representations.

- Automated tests for chart recommendations.

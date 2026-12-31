import type { QueryResponse } from '../../api'
import { toCsv } from '../overview/tableExport.ts'

/** Export original SQL column names, exact returned row values, and original order. */
export function analystCsv(result: QueryResponse['result']): string {
  return toCsv([result.columns, ...result.rows])
}

import {
	asyncBufferFromUrl,
	parquetMetadataAsync,
	parquetReadObjects,
	type AsyncBuffer,
	type FileMetaData
} from 'hyparquet';
import { compressors } from 'hyparquet-compressors';

const COMPACT_PARQUET_URL = `${import.meta.env.BASE_URL}rera-projects.parquet`;
const FULL_PARQUET_URL =
	'https://raw.githubusercontent.com/Vonter/karnataka-rera-projects/main/data/rera-projects-full.parquet';

export interface TableRow {
	project_id: string;
	reg_number: string;
	project_name: string;
	promoter_name: string;
	registration_date: Date | null;
	rowIndex: number;
}

export type ProjectRecord = Record<string, unknown>;

const TABLE_COLUMNS = [
	'project_id',
	'reg_number',
	'project_name',
	'promoter_name',
	'registration_date'
];

interface Source {
	file: AsyncBuffer;
	metadata: FileMetaData;
}

let tablePromise: Promise<TableRow[]> | null = null;
let indexPromise: Promise<Map<string, number>> | null = null;

const sourcePromises = new Map<string, Promise<Source>>();

async function getSource(url: string): Promise<Source> {
	let promise = sourcePromises.get(url);
	if (!promise) {
		promise = (async () => {
			// Range-backed buffer: slice() issues HTTP Range requests, so hyparquet
			// only downloads the footer plus the byte ranges a query actually needs
			// (falls back to buffering the whole file if the host ignores Range).
			const file = await asyncBufferFromUrl({ url });
			const metadata = await parquetMetadataAsync(file);
			return { file, metadata };
		})();
		sourcePromises.set(url, promise);
	}
	return promise;
}

export async function loadTable(): Promise<TableRow[]> {
	if (!tablePromise) {
		tablePromise = (async () => {
			const { file, metadata } = await getSource(COMPACT_PARQUET_URL);
			const raw = (await parquetReadObjects({
				file,
				metadata,
				compressors,
				columns: TABLE_COLUMNS
			})) as ProjectRecord[];

			const rows: TableRow[] = raw.map((r, rowIndex) => {
				const id = String(r.project_id);
				return {
					project_id: id,
					reg_number: (r.reg_number as string) ?? '',
					project_name: (r.project_name as string) ?? '',
					promoter_name: (r.promoter_name as string) ?? '',
					registration_date: (r.registration_date as Date) ?? null,
					rowIndex
				};
			});

			rows.sort((a, b) => {
				const at = a.registration_date?.getTime() ?? 0;
				const bt = b.registration_date?.getTime() ?? 0;
				return bt - at;
			});
			return rows;
		})();
	}
	return tablePromise;
}

async function getIndex(): Promise<Map<string, number>> {
	if (!indexPromise) {
		indexPromise = (async () => {
			const { file, metadata } = await getSource(FULL_PARQUET_URL);
			const ids = (await parquetReadObjects({
				file,
				metadata,
				compressors,
				columns: ['project_id']
			})) as ProjectRecord[];
			const map = new Map<string, number>();
			ids.forEach((r, rowIndex) => map.set(String(r.project_id), rowIndex));
			return map;
		})();
	}
	return indexPromise;
}

export async function loadProject(projectId: string): Promise<ProjectRecord | null> {
	// Resolve the row index straight from the full dataset so a direct visit to a
	// project page only downloads the full parquet (never the compact table).
	const index = await getIndex();
	const rowIndex = index.get(projectId);
	if (rowIndex === undefined) return null;

	const { file, metadata } = await getSource(FULL_PARQUET_URL);
	const rows = (await parquetReadObjects({
		file,
		metadata,
		compressors,
		rowStart: rowIndex,
		rowEnd: rowIndex + 1,
		// The full dataset is a single row group, so without the offset index a
		// one-row read would still pull every column chunk (~the whole file).
		// Enabling it limits each column to the offset index plus the page(s)
		// covering this row.
		useOffsetIndex: true
	})) as ProjectRecord[];
	return rows[0] ?? null;
}

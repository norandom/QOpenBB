// Synthetic native-widget envelopes. The installed widget metadata and rendering stay real.
const endpoints = {
  income: ["revenue", "income-statement", "USD"],
  ratios: ["asset_turnover", "ratios", "fraction"],
  historical: ["close", "historical-price-eod/full", "currency/share"],
  company: ["title", "news/stock", "text"],
};

export function nativeResponse(url) {
  const name = url.pathname.split("/").pop();
  const [field, endpoint, unit] = endpoints[name];
  const query = Object.fromEntries(
    [...url.searchParams].map(([key, value]) => [
      key,
      ["page", "limit"].includes(key)
        ? Number(value)
        : key === "use_cache"
          ? value === "true"
          : value,
    ]),
  );
  delete query.provider;
  const { symbol } = query;
  const statement = name === "income" || name === "ratios";
  const dateField = statement ? "period_ending" : "date";
  const dates = statement ? ["2025-06-30", "2024-06-30"] : ["2026-12-10"];
  const amounts =
    name === "historical" ? [{ AAPL: 37, MSFT: 17 }[symbol]] : [7, 3];
  const results = dates.map((day, i) =>
    name === "company"
      ? {
          symbol,
          date: day + "T09:00:00Z",
          title: symbol + " synthetic filing",
          content_status: "metadata_only",
        }
      : {
          symbol,
          [dateField]: day,
          [field]: amounts[i],
        },
  );
  const metadata = {
    schema_version: 1,
    dataset: url.pathname.split("/api/v1/")[1],
    provider: "fmp",
    retrieved_at: "2026-12-12T10:00:00Z",
    source: { endpoint },
    effective_query: query,
    observation_date_field: dateField,
    fields: {
      [field]: {
        definition: "Synthetic " + field,
        unit,
        scale: 1,
        observation_date_field: dateField,
        value_origin:
          name === "ratios" ? "provider_calculation" : "provider_observation",
        effective_frequency: statement ? "Annual" : "Daily",
        source: "fmp",
      },
    },
    bounds: {
      returned_count: dates.length,
      requested_limit: query.limit,
      effective_limit: query.limit,
      completeness: "unknown",
    },
  };
  if (name === "income")
    metadata.statement_provenance = {
      version: 1,
      rows: dates.map((day, i) => ({
        row_index: i,
        source_ordinal: i,
        period_end: day,
        fiscal_year: Number(day.slice(0, 4)),
        fiscal_period: "FY",
        requested_frequency: query.period,
      })),
    };
  return {
    results,
    extra: { results_metadata: { __qopenbb_financial__: metadata } },
  };
}

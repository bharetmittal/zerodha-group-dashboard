/** Best-effort category/AMC classification inferred from the fund name
 * string itself -- Kite's mf_holdings()/mf_sips() don't expose a structured
 * category or AMC field, only the free-text fund name, so this is pattern
 * matching, not authoritative data. Order matters: more specific phrases
 * are checked before the shorter ones they contain (e.g. "large and mid
 * cap" before "mid cap").
 */

const CATEGORY_RULES: [RegExp, string][] = [
  [/large\s*(and|&)\s*mid\s*cap/i, "Large & Mid Cap"],
  [/small\s*cap/i, "Small Cap"],
  [/mid\s*cap/i, "Mid Cap"],
  [/large\s*cap|bluechip/i, "Large Cap"],
  [/flexi\s*cap/i, "Flexi Cap"],
  [/multi\s*cap/i, "Multi Cap"],
  [/elss|tax\s*saver/i, "ELSS"],
  [/index|nifty|sensex/i, "Index"],
  [/liquid|gilt|\bdebt\b|\bbond\b|money\s*market/i, "Debt"],
  [/hybrid|balanced|equity\s*savings/i, "Hybrid"],
  [/digital|technology|pharma|banking|infrastructure|consumption|energy|manufacturing|healthcare/i, "Sectoral/Thematic"],
];

export function categoryFromFundName(fund: string): string {
  for (const [pattern, label] of CATEGORY_RULES) {
    if (pattern.test(fund)) return label;
  }
  return "Other";
}

const KNOWN_AMCS = [
  "Nippon India", "Parag Parikh", "Canara Robeco", "Aditya Birla Sun Life", "Franklin Templeton",
  "Mirae Asset", "Motilal Oswal", "Baroda BNP Paribas", "ICICI Prudential", "HDFC", "SBI", "Quant",
  "Tata", "Axis", "Kotak", "UTI", "IDFC", "PGIM", "Edelweiss", "Invesco", "Sundaram", "LIC",
  "Bandhan", "WhiteOak", "Union", "DSP", "360 ONE", "Navi", "Samco", "Trust", "Shriram", "Groww",
].sort((a, b) => b.length - a.length);

export function amcFromFundName(fund: string): string {
  const upper = fund.toUpperCase();
  for (const amc of KNOWN_AMCS) {
    if (upper.startsWith(amc.toUpperCase())) return amc;
  }
  return fund.split(/\s+/)[0] || "Other";
}

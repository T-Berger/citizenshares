export const numberFormat = new Intl.NumberFormat("en-IE");
const dates = new Intl.DateTimeFormat("en-IE", { dateStyle: "long", timeZone: "UTC" });

export function formatDate(value) {
  return dates.format(new Date(value + "T00:00:00Z"));
}

export function formatEuros(minorUnits) {
  const cents = BigInt(minorUnits);
  const whole = numberFormat.format(cents / 100n);
  const fraction = (cents % 100n).toString().padStart(2, "0");
  return "€" + whole + "." + fraction;
}

export function formatShares(units) {
  return numberFormat.format(units) + (units === 1 ? " share" : " shares");
}

export function formatMinimum(offer) {
  const cost = BigInt(offer.minimum_units) * BigInt(offer.unit_price_minor);
  return formatShares(offer.minimum_units) + " (" + formatEuros(cost) + ")";
}

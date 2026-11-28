// Adapted from Bklit UI sparkline geometry, commit 76299da6981e2494836be5ce842720a7fb057891 (MIT).
import {
  type CurveFactory,
  curveLinear,
  curveMonotoneX,
  curveNatural,
  curveStep,
  area as d3Area,
  line as d3Line,
} from "d3-shape";

export type SparklineCurve = "linear" | "monotone" | "natural" | "step";

export type SparklineDataKey<T> =
  | keyof T
  | ((datum: T, index: number) => number);

export interface SparklinePadding {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface SparklinePoint {
  x: number;
  y: number;
  /** NaN when the source value is missing. */
  value: number;
}

export interface SparklineLayout {
  points: SparklinePoint[];
  /** Pixel y of the baseline (0, clamped into the domain). */
  baselineY: number;
  /** Pixel width of one bar slot (bars only; 0 for line/area). */
  band: number;
  domain: [number, number];
}

const curves: Record<SparklineCurve, CurveFactory> = {
  linear: curveLinear,
  monotone: curveMonotoneX,
  natural: curveNatural,
  step: curveStep,
};

export function resolveSparklinePadding(
  padding: number | Partial<SparklinePadding> | undefined,
  fallback: number
): SparklinePadding {
  if (typeof padding === "number" || padding === undefined) {
    const p = padding ?? fallback;
    return { top: p, right: p, bottom: p, left: p };
  }
  return {
    top: padding.top ?? fallback,
    right: padding.right ?? fallback,
    bottom: padding.bottom ?? fallback,
    left: padding.left ?? fallback,
  };
}

export function resolveSparklineValues<T>(
  data: readonly T[],
  dataKey: SparklineDataKey<T>
): number[] {
  return data.map((datum, index) => {
    const raw =
      typeof dataKey === "function"
        ? dataKey(datum, index)
        : (datum as Record<PropertyKey, unknown>)[dataKey as PropertyKey];
    const value = typeof raw === "number" ? raw : Number(raw);
    return raw === null || raw === undefined ? Number.NaN : value;
  });
}

/**
 * Value domain for the sparkline. Bars always include zero so heights read
 * honestly; line/area hug the data unless `includeZero` is set.
 */
export function computeSparklineDomain(
  values: readonly number[],
  options: { yDomain?: [number?, number?]; includeZero?: boolean } = {}
): [number, number] {
  let min = Number.POSITIVE_INFINITY;
  let max = Number.NEGATIVE_INFINITY;
  for (const value of values) {
    if (Number.isFinite(value)) {
      if (value < min) {
        min = value;
      }
      if (value > max) {
        max = value;
      }
    }
  }
  if (min === Number.POSITIVE_INFINITY) {
    min = 0;
    max = 0;
  }
  if (options.includeZero) {
    min = Math.min(min, 0);
    max = Math.max(max, 0);
  }
  min = options.yDomain?.[0] ?? min;
  max = options.yDomain?.[1] ?? max;
  if (min === max) {
    // Flat series: centre the line instead of pinning it to an edge.
    return [min - 1, max + 1];
  }
  return [min, max];
}

export function computeSparklineLayout(
  values: readonly number[],
  options: {
    width: number;
    height: number;
    padding: SparklinePadding;
    domain: [number, number];
    kind: "point" | "band";
  }
): SparklineLayout {
  const { width, height, padding, domain, kind } = options;
  const innerWidth = Math.max(0, width - padding.left - padding.right);
  const innerHeight = Math.max(0, height - padding.top - padding.bottom);
  const [d0, d1] = domain;
  const yOf = (value: number) =>
    padding.top + innerHeight - ((value - d0) / (d1 - d0)) * innerHeight;

  const n = values.length;
  const band = kind === "band" && n > 0 ? innerWidth / n : 0;
  const step = n > 1 ? innerWidth / (n - 1) : 0;

  const points = values.map((value, i) => ({
    x:
      kind === "band"
        ? padding.left + band * (i + 0.5)
        : padding.left + (n > 1 ? step * i : innerWidth / 2),
    y: Number.isFinite(value) ? yOf(value) : Number.NaN,
    value,
  }));

  const baseline = Math.min(Math.max(0, d0), d1);
  return { points, baselineY: yOf(baseline), band, domain };
}

const isDefined = (point: SparklinePoint) => Number.isFinite(point.y);

export function buildSparklineLinePath(
  points: readonly SparklinePoint[],
  curve: SparklineCurve
): string {
  return (
    d3Line<SparklinePoint>()
      .defined(isDefined)
      .x((p) => p.x)
      .y((p) => p.y)
      .curve(curves[curve])(points as SparklinePoint[]) ?? ""
  );
}

export function buildSparklineAreaPath(
  points: readonly SparklinePoint[],
  curve: SparklineCurve,
  baselineY: number
): string {
  return (
    d3Area<SparklinePoint>()
      .defined(isDefined)
      .x((p) => p.x)
      .y0(baselineY)
      .y1((p) => p.y)
      .curve(curves[curve])(points as SparklinePoint[]) ?? ""
  );
}


/** One bar as a path segment, rounding the corners away from the baseline. */

import type { Position, Route } from '../simulation/protocol';

export function positionOnRoute(route: Route, progressMm: number): [number, number] {
  const points = route.points;
  if (!points.length) return [0, 0];
  if (points.length === 1 || route.distanceMm <= 0) return [points[0].x, points[0].z];
  const distances = route.pointProgressMm.length === points.length
    ? route.pointProgressMm
    : fallbackDistances(points, route.distanceMm);
  const progress = Math.max(0, Math.min(route.distanceMm, progressMm));
  let index = 1;
  while (index < distances.length && distances[index] < progress) index++;
  if (index >= points.length) {
    const last = points.at(-1)!;
    return [last.x, last.z];
  }
  const startDistance = distances[index - 1];
  const endDistance = distances[index];
  const fraction = endDistance === startDistance ? 1 : (progress - startDistance) / (endDistance - startDistance);
  const start = points[index - 1];
  const end = points[index];
  return [start.x + (end.x - start.x) * fraction, start.z + (end.z - start.z) * fraction];
}

export function extrapolatedProgress(route: Route, progressMm: number, elapsedSimulationMs: number): number {
  const extra = Math.floor(Math.max(0, elapsedSimulationMs) * 10 / 9);
  return Math.min(route.distanceMm, Math.max(0, progressMm + extra));
}

function fallbackDistances(points: readonly Position[], total: number): number[] {
  const distances = [0];
  for (let i = 1; i < points.length; i++) {
    const previous = points[i - 1];
    const current = points[i];
    distances.push(distances[i - 1] + Math.hypot(current.x - previous.x, current.z - previous.z) * 1000);
  }
  const measured = distances.at(-1) || 1;
  return distances.map(distance => distance * total / measured);
}

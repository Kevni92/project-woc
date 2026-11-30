import type { CharacterSummary, ControlledCharacter, Travel } from '../simulation/protocol';
import type { ClientState } from '../simulation/simulation-client';
import type { Point } from '../render/city-data';

export type MarkerKind = 'owned' | 'resident' | 'occupied' | 'ambient';

export function activityLabel(activity: CharacterSummary['activity']): string {
  return { Idle: 'Inaktiv', Traveling: 'Unterwegs', Working: 'Bei der Arbeit', Sleeping: 'Schlafend' }[activity];
}

export function tierLabel(tier: CharacterSummary['tier']): string {
  return tier === 'Resident' ? 'Bewohner' : 'Passant';
}

export function formatMinute(minute: number): string {
  return String(Math.floor(minute / 60)).padStart(2, '0') + ':' + String(minute % 60).padStart(2, '0');
}

export interface CharacterMarker {
  readonly id: string;
  readonly name: string;
  readonly kind: MarkerKind;
  readonly activity: CharacterSummary['activity'];
  readonly tier: CharacterSummary['tier'];
  readonly position: Point;
  readonly travel: Travel | null;
}

function markerKind(character: CharacterSummary, controlledId?: string): MarkerKind {
  if (character.id === controlledId) return 'owned';
  if (!character.eligible) return 'ambient';
  return character.occupied ? 'occupied' : 'resident';
}

export function projectMap(session?: ClientState, pending = false) {
  const connected = session?.status === 'connected';
  const view = connected ? session.view : null;
  const synchronizing = !!session?.synchronizing;
  const controlled = synchronizing ? null : view?.controlled;
  const characters = synchronizing ? [] : (view?.characters ?? []);
  const markers: CharacterMarker[] = characters.map(character => ({
    id: character.id,
    name: character.name,
    kind: markerKind(character, controlled?.id),
    activity: character.activity,
    tier: character.tier,
    position: [character.position.x, character.position.z],
    travel: character.travel,
  }));
  return {
    markers,
    gameMinutes: view?.gameMinutes,
    simulationTimeMs: view?.simulationTimeMs,
    timeFactor: view?.timeFactor,
    controlled: markers.find(marker => marker.kind === 'owned'),
    controlledData: (synchronizing ? null : view?.controlled) as ControlledCharacter | null | undefined,
    cash: controlled?.cash,
    travel: controlled?.travel,
    locationId: controlled?.locationId,
    canCommand: connected && !!view && !synchronizing && !pending,
    synchronizing,
  };
}

export function formatClock(minutes: number): string {
  const hour = Math.floor(minutes / 60);
  return String(hour % 24).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0');
}

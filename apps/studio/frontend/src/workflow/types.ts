import type { CanonEntity } from "../api";
import type { StudioSection } from "../app/StudioRegistry";

/** v4.29.0 -- "Creative Workflow Engine". The shared orchestration
 * contract every Studio's workflow knowledge conforms to. The engine
 * is NOT AI: every recommendation is a deterministic function of
 * governed Canon state, carries a structural reason, and is either
 * executable in one click or is not recommended at all. See
 * docs/architecture/CREATIVE_WORKFLOW_ENGINE.md. */

export interface WorkflowMilestone {
  label: string;
  done: boolean;
  /** Real counts behind the checkmark ("6/8"). Never a percentage. */
  detail: string;
}

export interface WorkflowDeepLink {
  /** Target Studio (a real routing key -- never a fabricated one). */
  section: StudioSection;
  /** Entity to preselect on arrival (`selectEntity`), so the target
   * Studio opens with context already chosen. */
  entityId?: string;
}

export interface WorkflowRecommendation {
  /** Stable identifier ("book.write", "hero.portrait", ...). */
  actionId: string;
  /** Button/title text ("Continue writing -- Chapter 3"). */
  title: string;
  /** The objective structural fact behind the recommendation
   * ("2 of 8 chapters have no prose yet."). Never analytical. */
  reason: string;
  /** Deterministic milestones for this entity -- real states only. */
  milestones: WorkflowMilestone[];
  /** Cross-studio execution: navigate + preselect. Omitted when the
   * action executes locally inside the hosting Studio (compile,
   * read, focus-this-record) -- the surface maps `actionId` to its
   * own local handler in that case. */
  deepLink?: WorkflowDeepLink;
  /** "Everything is complete" terminal state -- surfaces may render
   * this celebratorily; it still carries an executable action
   * (e.g. read/enjoy), never a dead "No recommendation". */
  complete?: boolean;
  /** Canon-Safe Story Workspace (plan rev 4, Phase 3): when several
   * real records tie, the recommendation lists them here and names no
   * single one -- the creator chooses. Never preselected. */
  choices?: WorkflowChoice[];
}

export interface WorkflowChoice {
  id: string;
  title: string;
}

/** Studio workflow knowledge. The engine stays Studio-agnostic:
 * resolvers register themselves; the shell never needs
 * Studio-specific logic. */
export interface WorkflowResolver {
  id: string;
  supports(entity: CanonEntity): boolean;
  resolve(
    entity: CanonEntity,
    entities: CanonEntity[],
  ): WorkflowRecommendation | null;
}

const RESOLVERS: WorkflowResolver[] = [];

export function registerWorkflowResolver(resolver: WorkflowResolver): void {
  if (!RESOLVERS.some((existing) => existing.id === resolver.id)) {
    RESOLVERS.push(resolver);
  }
}

/** First registered resolver that supports the entity wins --
 * registration order is module-import order, which is deterministic
 * for a given build. */
export function resolveWorkflow(
  entity: CanonEntity,
  entities: CanonEntity[],
): WorkflowRecommendation | null {
  for (const resolver of RESOLVERS) {
    if (resolver.supports(entity)) {
      return resolver.resolve(entity, entities);
    }
  }
  return null;
}

/**
 * #181 — what the backend answers is what the frontend expects. The OpenAPI of the backend (`openapi.json`) makes `api.generated.ts`; each line here
 * says that an answer of the backend can be used as the type the frontend has written by hand for it. When a route changes what it answers, the
 * generated type changes, the line stops compiling (`npm run build`, and CI), and the hand-written type — or the route — is the one to fix.
 */
import type { components } from './api.generated'
import type { CrossSpeciesAnswer, DecisionsAnswer, DetectionEventAnswer, McJob, RecentSessionAnswer, RelinkStatus, SavedProgressAnswer, SpeciesStats } from './types'

type Schemas = components['schemas']

/**
 * What the backend sends of a schema. The routes answer with `response_model_exclude_unset`, so a key that is optional is left out when it has no
 * value and never sent as `null`: the `| null` the OpenAPI says of it is dropped here. A key that is required keeps its `null`.
 */
type Sent<T> = T extends (infer Item)[] ? Sent<Item>[]
  : T extends object ? { [K in keyof T]: unknown extends T[K] ? T[K] : undefined extends T[K] ? Sent<NonNullable<T[K]>> | undefined : Sent<T[K]> }
  : T

/** `true` when what the backend answers (`Backend`) can be used as what the frontend expects (`Frontend`). */
type Answers<Backend, Frontend> = [Sent<Backend>] extends [Frontend] ? true : false

/** A type without some of its keys; unlike `Omit`, it keeps the index signature an answer with `extra="allow"` has. */
type Without<T, Keys extends string> = { [K in keyof T as K extends Keys ? never : K]: T[K] }

/** Fails to compile unless every entry is `true`. */
type AllTrue<T extends Record<string, true>> = T

export type Contract = AllTrue<{
  species: Answers<Schemas['SpeciesStats'], SpeciesStats>
  events: Answers<Schemas['GalleryEvent'], DetectionEventAnswer>
  progress: Answers<Schemas['SavedProgress'], SavedProgressAnswer>
  // `corrections` is a free record for the backend (`Document`); the rest of the decisions is checked.
  decisions: Answers<Without<Schemas['RoundDecisionsAnswer'], 'corrections'>, Without<DecisionsAnswer, 'corrections'>>
  crossSpecies: Answers<Schemas['CrossSpecies'], CrossSpeciesAnswer>
  relinkStatus: Answers<Schemas['RelinkStatus'], RelinkStatus>
  recentSession: Answers<Schemas['RecentSession'], RecentSessionAnswer>
  // `result` is a free record for the backend (`Document`) and a `McResult` for the frontend: what is checked is the rest of the job.
  mcJob: Answers<Without<Schemas['JobAnswer'], 'result'>, Without<McJob, 'result'>>
}>

import { ConnectorConfig, DataConnect, QueryRef, QueryPromise, ExecuteQueryOptions } from 'firebase/data-connect';

export const connectorConfig: ConnectorConfig;

export type TimestampString = string;
export type UUIDString = string;
export type Int64String = string;
export type DateString = string;




export interface CheckRecord_Key {
  id: string;
  __typename?: 'CheckRecord_Key';
}

export interface Claim_Key {
  id: string;
  __typename?: 'Claim_Key';
}

export interface Community_Key {
  id: string;
  __typename?: 'Community_Key';
}

export interface EntitiesByIdsData {
  entities: ({
    id: string;
    name: string;
    type: string;
    description?: string | null;
    communityId?: string | null;
  } & Entity_Key)[];
}

export interface EntitiesByIdsVariables {
  ids: string[];
}

export interface EntityEdge_Key {
  a: string;
  b: string;
  __typename?: 'EntityEdge_Key';
}

export interface EntityEdgesData {
  entityEdges: ({
    a: string;
    b: string;
    relation: string;
    weight: number;
  } & EntityEdge_Key)[];
}

export interface EntityEdgesVariables {
  ids: string[];
}

export interface Entity_Key {
  id: string;
  __typename?: 'Entity_Key';
}

export interface Event_Key {
  id: string;
  __typename?: 'Event_Key';
}

export interface Explainer_Key {
  storyId: string;
  __typename?: 'Explainer_Key';
}

export interface Follow_Key {
  uid: string;
  storyId: string;
  __typename?: 'Follow_Key';
}

export interface IngestMarker_Key {
  checkId: string;
  __typename?: 'IngestMarker_Key';
}

export interface Meta_Key {
  key: string;
  __typename?: 'Meta_Key';
}

export interface RecentStoriesData {
  stories: ({
    id: string;
    title: string;
    summary?: string | null;
    status: string;
    lastUpdatedAt: TimestampString;
    entityIds: string[];
  } & Story_Key)[];
}

export interface RecentStoriesVariables {
  limit: number;
}

export interface Source_Key {
  id: string;
  __typename?: 'Source_Key';
}

export interface StoryBundleData {
  story?: {
    id: string;
    title: string;
    summary?: string | null;
    status: string;
    lastUpdatedAt: TimestampString;
    lastCheckedAt?: TimestampString | null;
    followerCount: number;
    communityId?: string | null;
    entityIds: string[];
  } & Story_Key;
  events: ({
    id: string;
    storyId: string;
    date: string;
    headline: string;
    description?: string | null;
    sourceIds: string[];
  } & Event_Key)[];
  claims: ({
    id: string;
    storyId: string;
    eventId: string;
    claimKey: string;
    subject: string;
    predicate: string;
    value: string;
    asOf?: string | null;
    status: string;
    supersededBy?: string | null;
    reason?: string | null;
    sourceIds: string[];
  } & Claim_Key)[];
  sources: ({
    id: string;
    url: string;
    publisher: string;
    title?: string | null;
    publishedAt?: string | null;
    storyId?: string | null;
  } & Source_Key)[];
}

export interface StoryBundleVariables {
  id: string;
}

export interface Story_Key {
  id: string;
  __typename?: 'Story_Key';
}

export interface Usage_Key {
  uid: string;
  day: string;
  feature: string;
  __typename?: 'Usage_Key';
}

interface StoryBundleRef {
  /* Allow users to create refs without passing in DataConnect */
  (vars: StoryBundleVariables): QueryRef<StoryBundleData, StoryBundleVariables>;
  /* Allow users to pass in custom DataConnect instances */
  (dc: DataConnect, vars: StoryBundleVariables): QueryRef<StoryBundleData, StoryBundleVariables>;
  operationName: string;
}
export const storyBundleRef: StoryBundleRef;

export function storyBundle(vars: StoryBundleVariables, options?: ExecuteQueryOptions): QueryPromise<StoryBundleData, StoryBundleVariables>;
export function storyBundle(dc: DataConnect, vars: StoryBundleVariables, options?: ExecuteQueryOptions): QueryPromise<StoryBundleData, StoryBundleVariables>;

interface EntitiesByIdsRef {
  /* Allow users to create refs without passing in DataConnect */
  (vars: EntitiesByIdsVariables): QueryRef<EntitiesByIdsData, EntitiesByIdsVariables>;
  /* Allow users to pass in custom DataConnect instances */
  (dc: DataConnect, vars: EntitiesByIdsVariables): QueryRef<EntitiesByIdsData, EntitiesByIdsVariables>;
  operationName: string;
}
export const entitiesByIdsRef: EntitiesByIdsRef;

export function entitiesByIds(vars: EntitiesByIdsVariables, options?: ExecuteQueryOptions): QueryPromise<EntitiesByIdsData, EntitiesByIdsVariables>;
export function entitiesByIds(dc: DataConnect, vars: EntitiesByIdsVariables, options?: ExecuteQueryOptions): QueryPromise<EntitiesByIdsData, EntitiesByIdsVariables>;

interface RecentStoriesRef {
  /* Allow users to create refs without passing in DataConnect */
  (vars: RecentStoriesVariables): QueryRef<RecentStoriesData, RecentStoriesVariables>;
  /* Allow users to pass in custom DataConnect instances */
  (dc: DataConnect, vars: RecentStoriesVariables): QueryRef<RecentStoriesData, RecentStoriesVariables>;
  operationName: string;
}
export const recentStoriesRef: RecentStoriesRef;

export function recentStories(vars: RecentStoriesVariables, options?: ExecuteQueryOptions): QueryPromise<RecentStoriesData, RecentStoriesVariables>;
export function recentStories(dc: DataConnect, vars: RecentStoriesVariables, options?: ExecuteQueryOptions): QueryPromise<RecentStoriesData, RecentStoriesVariables>;

interface EntityEdgesRef {
  /* Allow users to create refs without passing in DataConnect */
  (vars: EntityEdgesVariables): QueryRef<EntityEdgesData, EntityEdgesVariables>;
  /* Allow users to pass in custom DataConnect instances */
  (dc: DataConnect, vars: EntityEdgesVariables): QueryRef<EntityEdgesData, EntityEdgesVariables>;
  operationName: string;
}
export const entityEdgesRef: EntityEdgesRef;

export function entityEdges(vars: EntityEdgesVariables, options?: ExecuteQueryOptions): QueryPromise<EntityEdgesData, EntityEdgesVariables>;
export function entityEdges(dc: DataConnect, vars: EntityEdgesVariables, options?: ExecuteQueryOptions): QueryPromise<EntityEdgesData, EntityEdgesVariables>;


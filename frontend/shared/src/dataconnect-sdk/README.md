# Generated TypeScript README
This README will guide you through the process of using the generated JavaScript SDK package for the connector `web`. It will also provide examples on how to use your generated SDK to call your Data Connect queries and mutations.

***NOTE:** This README is generated alongside the generated SDK. If you make changes to this file, they will be overwritten when the SDK is regenerated.*

# Table of Contents
- [**Overview**](#generated-javascript-readme)
- [**Accessing the connector**](#accessing-the-connector)
  - [*Connecting to the local Emulator*](#connecting-to-the-local-emulator)
- [**Queries**](#queries)
  - [*StoryBundle*](#storybundle)
  - [*EntitiesByIds*](#entitiesbyids)
  - [*RecentStories*](#recentstories)
  - [*EntityEdges*](#entityedges)
- [**Mutations**](#mutations)

# Accessing the connector
A connector is a collection of Queries and Mutations. One SDK is generated for each connector - this SDK is generated for the connector `web`. You can find more information about connectors in the [Data Connect documentation](https://firebase.google.com/docs/data-connect#how-does).

You can use this generated SDK by importing from the package `@threadnews/dataconnect` as shown below. Both CommonJS and ESM imports are supported.

You can also follow the instructions from the [Data Connect documentation](https://firebase.google.com/docs/data-connect/web-sdk#set-client).

```typescript
import { getDataConnect } from 'firebase/data-connect';
import { connectorConfig } from '@threadnews/dataconnect';

const dataConnect = getDataConnect(connectorConfig);
```

## Connecting to the local Emulator
By default, the connector will connect to the production service.

To connect to the emulator, you can use the following code.
You can also follow the emulator instructions from the [Data Connect documentation](https://firebase.google.com/docs/data-connect/web-sdk#instrument-clients).

```typescript
import { connectDataConnectEmulator, getDataConnect } from 'firebase/data-connect';
import { connectorConfig } from '@threadnews/dataconnect';

const dataConnect = getDataConnect(connectorConfig);
connectDataConnectEmulator(dataConnect, 'localhost', 9399);
```

After it's initialized, you can call your Data Connect [queries](#queries) and [mutations](#mutations) from your generated SDK.

# Queries

There are two ways to execute a Data Connect Query using the generated Web SDK:
- Using a Query Reference function, which returns a `QueryRef`
  - The `QueryRef` can be used as an argument to `executeQuery()`, which will execute the Query and return a `QueryPromise`
- Using an action shortcut function, which returns a `QueryPromise`
  - Calling the action shortcut function will execute the Query and return a `QueryPromise`

The following is true for both the action shortcut function and the `QueryRef` function:
- The `QueryPromise` returned will resolve to the result of the Query once it has finished executing
- If the Query accepts arguments, both the action shortcut function and the `QueryRef` function accept a single argument: an object that contains all the required variables (and the optional variables) for the Query
- Both functions can be called with or without passing in a `DataConnect` instance as an argument. If no `DataConnect` argument is passed in, then the generated SDK will call `getDataConnect(connectorConfig)` behind the scenes for you.

Below are examples of how to use the `web` connector's generated functions to execute each query. You can also follow the examples from the [Data Connect documentation](https://firebase.google.com/docs/data-connect/web-sdk#using-queries).

## StoryBundle
You can execute the `StoryBundle` query using the following action shortcut function, or by calling `executeQuery()` after calling the following `QueryRef` function, both of which are defined in [dataconnect-sdk/index.d.ts](./index.d.ts):
```typescript
storyBundle(vars: StoryBundleVariables, options?: ExecuteQueryOptions): QueryPromise<StoryBundleData, StoryBundleVariables>;

interface StoryBundleRef {
  ...
  /* Allow users to create refs without passing in DataConnect */
  (vars: StoryBundleVariables): QueryRef<StoryBundleData, StoryBundleVariables>;
}
export const storyBundleRef: StoryBundleRef;
```
You can also pass in a `DataConnect` instance to the action shortcut function or `QueryRef` function.
```typescript
storyBundle(dc: DataConnect, vars: StoryBundleVariables, options?: ExecuteQueryOptions): QueryPromise<StoryBundleData, StoryBundleVariables>;

interface StoryBundleRef {
  ...
  (dc: DataConnect, vars: StoryBundleVariables): QueryRef<StoryBundleData, StoryBundleVariables>;
}
export const storyBundleRef: StoryBundleRef;
```

If you need the name of the operation without creating a ref, you can retrieve the operation name by calling the `operationName` property on the storyBundleRef:
```typescript
const name = storyBundleRef.operationName;
console.log(name);
```

### Variables
The `StoryBundle` query requires an argument of type `StoryBundleVariables`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:

```typescript
export interface StoryBundleVariables {
  id: string;
}
```
### Return Type
Recall that executing the `StoryBundle` query returns a `QueryPromise` that resolves to an object with a `data` property.

The `data` property is an object of type `StoryBundleData`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:
```typescript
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
```
### Using `StoryBundle`'s action shortcut function

```typescript
import { getDataConnect } from 'firebase/data-connect';
import { connectorConfig, storyBundle, StoryBundleVariables } from '@threadnews/dataconnect';

// The `StoryBundle` query requires an argument of type `StoryBundleVariables`:
const storyBundleVars: StoryBundleVariables = {
  id: ..., 
};

// Call the `storyBundle()` function to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await storyBundle(storyBundleVars);
// Variables can be defined inline as well.
const { data } = await storyBundle({ id: ..., });

// You can also pass in a `DataConnect` instance to the action shortcut function.
const dataConnect = getDataConnect(connectorConfig);
const { data } = await storyBundle(dataConnect, storyBundleVars);

console.log(data.story);
console.log(data.events);
console.log(data.claims);
console.log(data.sources);

// Or, you can use the `Promise` API.
storyBundle(storyBundleVars).then((response) => {
  const data = response.data;
  console.log(data.story);
  console.log(data.events);
  console.log(data.claims);
  console.log(data.sources);
});
```

### Using `StoryBundle`'s `QueryRef` function

```typescript
import { getDataConnect, executeQuery } from 'firebase/data-connect';
import { connectorConfig, storyBundleRef, StoryBundleVariables } from '@threadnews/dataconnect';

// The `StoryBundle` query requires an argument of type `StoryBundleVariables`:
const storyBundleVars: StoryBundleVariables = {
  id: ..., 
};

// Call the `storyBundleRef()` function to get a reference to the query.
const ref = storyBundleRef(storyBundleVars);
// Variables can be defined inline as well.
const ref = storyBundleRef({ id: ..., });

// You can also pass in a `DataConnect` instance to the `QueryRef` function.
const dataConnect = getDataConnect(connectorConfig);
const ref = storyBundleRef(dataConnect, storyBundleVars);

// Call `executeQuery()` on the reference to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await executeQuery(ref);

console.log(data.story);
console.log(data.events);
console.log(data.claims);
console.log(data.sources);

// Or, you can use the `Promise` API.
executeQuery(ref).then((response) => {
  const data = response.data;
  console.log(data.story);
  console.log(data.events);
  console.log(data.claims);
  console.log(data.sources);
});
```

## EntitiesByIds
You can execute the `EntitiesByIds` query using the following action shortcut function, or by calling `executeQuery()` after calling the following `QueryRef` function, both of which are defined in [dataconnect-sdk/index.d.ts](./index.d.ts):
```typescript
entitiesByIds(vars: EntitiesByIdsVariables, options?: ExecuteQueryOptions): QueryPromise<EntitiesByIdsData, EntitiesByIdsVariables>;

interface EntitiesByIdsRef {
  ...
  /* Allow users to create refs without passing in DataConnect */
  (vars: EntitiesByIdsVariables): QueryRef<EntitiesByIdsData, EntitiesByIdsVariables>;
}
export const entitiesByIdsRef: EntitiesByIdsRef;
```
You can also pass in a `DataConnect` instance to the action shortcut function or `QueryRef` function.
```typescript
entitiesByIds(dc: DataConnect, vars: EntitiesByIdsVariables, options?: ExecuteQueryOptions): QueryPromise<EntitiesByIdsData, EntitiesByIdsVariables>;

interface EntitiesByIdsRef {
  ...
  (dc: DataConnect, vars: EntitiesByIdsVariables): QueryRef<EntitiesByIdsData, EntitiesByIdsVariables>;
}
export const entitiesByIdsRef: EntitiesByIdsRef;
```

If you need the name of the operation without creating a ref, you can retrieve the operation name by calling the `operationName` property on the entitiesByIdsRef:
```typescript
const name = entitiesByIdsRef.operationName;
console.log(name);
```

### Variables
The `EntitiesByIds` query requires an argument of type `EntitiesByIdsVariables`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:

```typescript
export interface EntitiesByIdsVariables {
  ids: string[];
}
```
### Return Type
Recall that executing the `EntitiesByIds` query returns a `QueryPromise` that resolves to an object with a `data` property.

The `data` property is an object of type `EntitiesByIdsData`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:
```typescript
export interface EntitiesByIdsData {
  entities: ({
    id: string;
    name: string;
    type: string;
    description?: string | null;
    communityId?: string | null;
  } & Entity_Key)[];
}
```
### Using `EntitiesByIds`'s action shortcut function

```typescript
import { getDataConnect } from 'firebase/data-connect';
import { connectorConfig, entitiesByIds, EntitiesByIdsVariables } from '@threadnews/dataconnect';

// The `EntitiesByIds` query requires an argument of type `EntitiesByIdsVariables`:
const entitiesByIdsVars: EntitiesByIdsVariables = {
  ids: ..., 
};

// Call the `entitiesByIds()` function to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await entitiesByIds(entitiesByIdsVars);
// Variables can be defined inline as well.
const { data } = await entitiesByIds({ ids: ..., });

// You can also pass in a `DataConnect` instance to the action shortcut function.
const dataConnect = getDataConnect(connectorConfig);
const { data } = await entitiesByIds(dataConnect, entitiesByIdsVars);

console.log(data.entities);

// Or, you can use the `Promise` API.
entitiesByIds(entitiesByIdsVars).then((response) => {
  const data = response.data;
  console.log(data.entities);
});
```

### Using `EntitiesByIds`'s `QueryRef` function

```typescript
import { getDataConnect, executeQuery } from 'firebase/data-connect';
import { connectorConfig, entitiesByIdsRef, EntitiesByIdsVariables } from '@threadnews/dataconnect';

// The `EntitiesByIds` query requires an argument of type `EntitiesByIdsVariables`:
const entitiesByIdsVars: EntitiesByIdsVariables = {
  ids: ..., 
};

// Call the `entitiesByIdsRef()` function to get a reference to the query.
const ref = entitiesByIdsRef(entitiesByIdsVars);
// Variables can be defined inline as well.
const ref = entitiesByIdsRef({ ids: ..., });

// You can also pass in a `DataConnect` instance to the `QueryRef` function.
const dataConnect = getDataConnect(connectorConfig);
const ref = entitiesByIdsRef(dataConnect, entitiesByIdsVars);

// Call `executeQuery()` on the reference to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await executeQuery(ref);

console.log(data.entities);

// Or, you can use the `Promise` API.
executeQuery(ref).then((response) => {
  const data = response.data;
  console.log(data.entities);
});
```

## RecentStories
You can execute the `RecentStories` query using the following action shortcut function, or by calling `executeQuery()` after calling the following `QueryRef` function, both of which are defined in [dataconnect-sdk/index.d.ts](./index.d.ts):
```typescript
recentStories(vars: RecentStoriesVariables, options?: ExecuteQueryOptions): QueryPromise<RecentStoriesData, RecentStoriesVariables>;

interface RecentStoriesRef {
  ...
  /* Allow users to create refs without passing in DataConnect */
  (vars: RecentStoriesVariables): QueryRef<RecentStoriesData, RecentStoriesVariables>;
}
export const recentStoriesRef: RecentStoriesRef;
```
You can also pass in a `DataConnect` instance to the action shortcut function or `QueryRef` function.
```typescript
recentStories(dc: DataConnect, vars: RecentStoriesVariables, options?: ExecuteQueryOptions): QueryPromise<RecentStoriesData, RecentStoriesVariables>;

interface RecentStoriesRef {
  ...
  (dc: DataConnect, vars: RecentStoriesVariables): QueryRef<RecentStoriesData, RecentStoriesVariables>;
}
export const recentStoriesRef: RecentStoriesRef;
```

If you need the name of the operation without creating a ref, you can retrieve the operation name by calling the `operationName` property on the recentStoriesRef:
```typescript
const name = recentStoriesRef.operationName;
console.log(name);
```

### Variables
The `RecentStories` query requires an argument of type `RecentStoriesVariables`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:

```typescript
export interface RecentStoriesVariables {
  limit: number;
}
```
### Return Type
Recall that executing the `RecentStories` query returns a `QueryPromise` that resolves to an object with a `data` property.

The `data` property is an object of type `RecentStoriesData`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:
```typescript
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
```
### Using `RecentStories`'s action shortcut function

```typescript
import { getDataConnect } from 'firebase/data-connect';
import { connectorConfig, recentStories, RecentStoriesVariables } from '@threadnews/dataconnect';

// The `RecentStories` query requires an argument of type `RecentStoriesVariables`:
const recentStoriesVars: RecentStoriesVariables = {
  limit: ..., 
};

// Call the `recentStories()` function to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await recentStories(recentStoriesVars);
// Variables can be defined inline as well.
const { data } = await recentStories({ limit: ..., });

// You can also pass in a `DataConnect` instance to the action shortcut function.
const dataConnect = getDataConnect(connectorConfig);
const { data } = await recentStories(dataConnect, recentStoriesVars);

console.log(data.stories);

// Or, you can use the `Promise` API.
recentStories(recentStoriesVars).then((response) => {
  const data = response.data;
  console.log(data.stories);
});
```

### Using `RecentStories`'s `QueryRef` function

```typescript
import { getDataConnect, executeQuery } from 'firebase/data-connect';
import { connectorConfig, recentStoriesRef, RecentStoriesVariables } from '@threadnews/dataconnect';

// The `RecentStories` query requires an argument of type `RecentStoriesVariables`:
const recentStoriesVars: RecentStoriesVariables = {
  limit: ..., 
};

// Call the `recentStoriesRef()` function to get a reference to the query.
const ref = recentStoriesRef(recentStoriesVars);
// Variables can be defined inline as well.
const ref = recentStoriesRef({ limit: ..., });

// You can also pass in a `DataConnect` instance to the `QueryRef` function.
const dataConnect = getDataConnect(connectorConfig);
const ref = recentStoriesRef(dataConnect, recentStoriesVars);

// Call `executeQuery()` on the reference to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await executeQuery(ref);

console.log(data.stories);

// Or, you can use the `Promise` API.
executeQuery(ref).then((response) => {
  const data = response.data;
  console.log(data.stories);
});
```

## EntityEdges
You can execute the `EntityEdges` query using the following action shortcut function, or by calling `executeQuery()` after calling the following `QueryRef` function, both of which are defined in [dataconnect-sdk/index.d.ts](./index.d.ts):
```typescript
entityEdges(vars: EntityEdgesVariables, options?: ExecuteQueryOptions): QueryPromise<EntityEdgesData, EntityEdgesVariables>;

interface EntityEdgesRef {
  ...
  /* Allow users to create refs without passing in DataConnect */
  (vars: EntityEdgesVariables): QueryRef<EntityEdgesData, EntityEdgesVariables>;
}
export const entityEdgesRef: EntityEdgesRef;
```
You can also pass in a `DataConnect` instance to the action shortcut function or `QueryRef` function.
```typescript
entityEdges(dc: DataConnect, vars: EntityEdgesVariables, options?: ExecuteQueryOptions): QueryPromise<EntityEdgesData, EntityEdgesVariables>;

interface EntityEdgesRef {
  ...
  (dc: DataConnect, vars: EntityEdgesVariables): QueryRef<EntityEdgesData, EntityEdgesVariables>;
}
export const entityEdgesRef: EntityEdgesRef;
```

If you need the name of the operation without creating a ref, you can retrieve the operation name by calling the `operationName` property on the entityEdgesRef:
```typescript
const name = entityEdgesRef.operationName;
console.log(name);
```

### Variables
The `EntityEdges` query requires an argument of type `EntityEdgesVariables`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:

```typescript
export interface EntityEdgesVariables {
  ids: string[];
}
```
### Return Type
Recall that executing the `EntityEdges` query returns a `QueryPromise` that resolves to an object with a `data` property.

The `data` property is an object of type `EntityEdgesData`, which is defined in [dataconnect-sdk/index.d.ts](./index.d.ts). It has the following fields:
```typescript
export interface EntityEdgesData {
  entityEdges: ({
    a: string;
    b: string;
    relation: string;
    weight: number;
  } & EntityEdge_Key)[];
}
```
### Using `EntityEdges`'s action shortcut function

```typescript
import { getDataConnect } from 'firebase/data-connect';
import { connectorConfig, entityEdges, EntityEdgesVariables } from '@threadnews/dataconnect';

// The `EntityEdges` query requires an argument of type `EntityEdgesVariables`:
const entityEdgesVars: EntityEdgesVariables = {
  ids: ..., 
};

// Call the `entityEdges()` function to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await entityEdges(entityEdgesVars);
// Variables can be defined inline as well.
const { data } = await entityEdges({ ids: ..., });

// You can also pass in a `DataConnect` instance to the action shortcut function.
const dataConnect = getDataConnect(connectorConfig);
const { data } = await entityEdges(dataConnect, entityEdgesVars);

console.log(data.entityEdges);

// Or, you can use the `Promise` API.
entityEdges(entityEdgesVars).then((response) => {
  const data = response.data;
  console.log(data.entityEdges);
});
```

### Using `EntityEdges`'s `QueryRef` function

```typescript
import { getDataConnect, executeQuery } from 'firebase/data-connect';
import { connectorConfig, entityEdgesRef, EntityEdgesVariables } from '@threadnews/dataconnect';

// The `EntityEdges` query requires an argument of type `EntityEdgesVariables`:
const entityEdgesVars: EntityEdgesVariables = {
  ids: ..., 
};

// Call the `entityEdgesRef()` function to get a reference to the query.
const ref = entityEdgesRef(entityEdgesVars);
// Variables can be defined inline as well.
const ref = entityEdgesRef({ ids: ..., });

// You can also pass in a `DataConnect` instance to the `QueryRef` function.
const dataConnect = getDataConnect(connectorConfig);
const ref = entityEdgesRef(dataConnect, entityEdgesVars);

// Call `executeQuery()` on the reference to execute the query.
// You can use the `await` keyword to wait for the promise to resolve.
const { data } = await executeQuery(ref);

console.log(data.entityEdges);

// Or, you can use the `Promise` API.
executeQuery(ref).then((response) => {
  const data = response.data;
  console.log(data.entityEdges);
});
```

# Mutations

No mutations were generated for the `web` connector.

If you want to learn more about how to use mutations in Data Connect, you can follow the examples from the [Data Connect documentation](https://firebase.google.com/docs/data-connect/web-sdk#using-mutations).


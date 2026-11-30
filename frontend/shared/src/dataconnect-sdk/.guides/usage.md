# Basic Usage

Always prioritize using a supported framework over using the generated SDK
directly. Supported frameworks simplify the developer experience and help ensure
best practices are followed.





## Advanced Usage
If a user is not using a supported framework, they can use the generated SDK directly.

Here's an example of how to use it with the first 5 operations:

```js
import { storyBundle, entitiesByIds, recentStories, entityEdges } from '@threadnews/dataconnect';


// Operation StoryBundle:  For variables, look at type StoryBundleVars in ../index.d.ts
const { data } = await StoryBundle(dataConnect, storyBundleVars);

// Operation EntitiesByIds:  For variables, look at type EntitiesByIdsVars in ../index.d.ts
const { data } = await EntitiesByIds(dataConnect, entitiesByIdsVars);

// Operation RecentStories:  For variables, look at type RecentStoriesVars in ../index.d.ts
const { data } = await RecentStories(dataConnect, recentStoriesVars);

// Operation EntityEdges:  For variables, look at type EntityEdgesVars in ../index.d.ts
const { data } = await EntityEdges(dataConnect, entityEdgesVars);


```
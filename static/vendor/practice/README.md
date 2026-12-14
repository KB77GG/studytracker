# Practice animation assets

These are local browser files. No Node step is required to run Flask.
Rebuild in an empty temporary directory and copy the outputs here.

```sh
npm install --ignore-scripts --no-audit --no-fund --save-exact motion@15.0.2 framer-motion@15.0.2 motion-dom@15.0.2 motion-utils@15.0.0 esbuild@0.25.12
echo 'export {animate} from "motion/mini";' | node_modules/.bin/esbuild --bundle --minify --format=iife --global-name=MotionMini --outfile=motion-mini.js
cp node_modules/motion/LICENSE.md MOTION-LICENSE.md
cp node_modules/framer-motion/LICENSE.md FRAMER-MOTION-LICENSE.md
```

Motion, motion-dom and motion-utils share the same MIT notice. The completion mark is original to StudyTracker: inline SVG built in `static/js/practice_motion.js` and animated in `static/css/practice_motion.css`, so it needs no player or download.

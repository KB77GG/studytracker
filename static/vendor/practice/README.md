# Practice animation assets

These are local browser files. No Node step is required to run Flask.
Rebuild in an empty temporary directory and copy the outputs here.

```sh
npm install --ignore-scripts --no-audit --no-fund --save-exact motion@15.0.2 framer-motion@15.0.2 motion-dom@15.0.2 motion-utils@15.0.0 esbuild@0.25.12
echo 'export {animate} from "motion/mini";' | node_modules/.bin/esbuild --bundle --minify --format=iife --global-name=MotionMini --outfile=motion-mini.js
cp node_modules/motion/LICENSE.md MOTION-LICENSE.md
cp node_modules/framer-motion/LICENSE.md FRAMER-MOTION-LICENSE.md
npm pack lottie-web@5.13.0 --ignore-scripts
tar -xOzf lottie-web-5.13.0.tgz package/build/player/lottie_light.min.js > lottie_light.min.js
tar -xOzf lottie-web-5.13.0.tgz package/LICENSE.md > LOTTIE-LICENSE.md
```

Motion, motion-dom and motion-utils share the same MIT notice. The SVG-only light Lottie player loads on confirmed completion. The checkmark animation is original to StudyTracker.

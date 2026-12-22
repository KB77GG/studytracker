// This identifier and distribution boundary belong to the lab only.
module.exports = {
  packagerConfig: {
    appBundleId: 'xin.studytracker.sagepath.lab',
    asar: true,
    ignore: /^\/(?!package\.json$|dist(?:$|\/main(?:$|\/)))/,
  },
  makers: [],
  publishers: [],
};

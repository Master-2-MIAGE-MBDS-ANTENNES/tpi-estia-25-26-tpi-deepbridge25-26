window.config = {
  routerBasename: "/",
  extensions: [],
  modes: [],
  showStudyList: true,
  dataSources: [
    {
      namespace: "@ohif/extension-default.dataSourcesModule.dicomweb",
      sourceName: "orthanc",
      configuration: {
        friendlyName: "DeepBridge Orthanc",
        name: "orthanc",
        wadoUriRoot: "http://localhost:8042/wado",
        qidoRoot: "http://localhost:8042/dicom-web",
        wadoRoot: "http://localhost:8042/dicom-web",
        qidoSupportsIncludeField: false,
        imageRendering: "wadors",
        thumbnailRendering: "wadors",
        enableStudyLazyLoad: true,
        supportsFuzzyMatching: false,
        supportsWildcard: false,
      },
    },
  ],
  defaultDataSourceName: "orthanc",
};

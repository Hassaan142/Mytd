//@flow

export default {
  speed: {
    name: 'speed',
    linesCount: 2,
    linesColor: '#00b3ff',
    extraLinesColor: '#54636a',
    addLineNames: false,
    hints: {
      title: 'analysis.distanceHintsTitle',
      texts: ['analysis.distanceHint1', 'analysis.distanceHint2', 'analysis.distanceHint3'],
    },
  },
  traffic: {
    name: 'traffic',
    linesCount: 8,
    linesColor: '#ff0000',
    addLineNames: true,
    hints: {
      title: 'analysis.countingLinesHintsTitle',
      texts: [
        'analysis.countingLinesHint1',
        'analysis.countingLinesHint2',
        'analysis.countingLinesHint3',
      ],
    },
  },
};

//@flow
import Leaflet from 'leaflet';

const defaultProps = {
  iconSize: [32, 37],
  iconAnchor: [16, 37],
  popupAnchor: [0, -37],
};

const getIcon = (name: string) => ({
  default: Leaflet.icon({
    ...defaultProps,
    iconUrl: require(`../../../public/icons/${name}.png`),
  }),
  active: Leaflet.icon({
    ...defaultProps,
    iconUrl: require(`../../../public/icons/${name}-active.png`),
  }),
});

export default {
  argos: getIcon('van'),
  road: getIcon('road'),
  junction: getIcon('junction'),
  workcase: getIcon('workcase'),
  argosNew: getIcon('van-new'),
  argosEmpty: getIcon('van-empty'),
  airgreen: getIcon('airgreen'),
  airgreenEmpty: getIcon('airgreen-empty'),
};

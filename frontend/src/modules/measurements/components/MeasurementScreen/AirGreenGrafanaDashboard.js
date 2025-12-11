//@flow
import React, { Fragment } from 'react';

type Props = {
  serial: string,
  fromDate: Date,
  toDate: Date,
  grafana: {
    host?: string,
    port?: number,
    dashboardUrlPath: string,
    orgId: number,
  },
};

const AirGreenGrafanaDashboard = ({ serial, fromDate, toDate, grafana }: Props) => {
  const from = fromDate.valueOf();
  const to = toDate.valueOf();
  const grafanaHost =
    (typeof grafana.host === 'undefined' ? window.location.hostname : grafana.host) +
    (typeof grafana.port === 'undefined' ? '' : ':' + grafana.port);

  return (
    <Fragment>
      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=5&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=2&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=7&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=10&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=6&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=9&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=4&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=12&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=11&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=13&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />

      <iframe
        title="airgreen"
        src={`//${grafanaHost}${grafana.dashboardUrlPath}?orgId=${grafana.orgId}&from=${from}&to=${to}&theme=light&panelId=14&var-serial=${serial}`}
        width="100%"
        height="500"
        frameBorder="0"
      />
    </Fragment>
  );
};

export default AirGreenGrafanaDashboard;

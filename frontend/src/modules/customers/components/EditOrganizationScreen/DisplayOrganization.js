//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Header, Divider, Icon, Grid, Label } from 'semantic-ui-react';
import type { Organization } from 'modules/auth/typedefs';
import { countries } from 'fixtures';

type Props = {
  entity: Organization,
};

const DisplayOrganization = ({ entity }: Props) => {
  const country = countries.find(c => c[0] === entity.address.countryCode);
  return (
    <Fragment>
      <Divider />
      <Header size="small" style={{ marginBottom: '2em' }}>
        <Icon name="file outline" />
        <Header.Content>
          <T>Base data</T>
        </Header.Content>
      </Header>
      <Grid columns={2} style={{ marginBottom: '1em' }}>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Name</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.name}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Unit</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.unit}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Homepage</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.homepage}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Timezone</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.timezone}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Admin</T>
            </b>
          </Grid.Column>
          <Grid.Column>
            {entity.organizationAdminUser && (
              <Label as="a" href={`mailto:${entity.organizationAdminUser.email}`}>
                <Icon name="mail" />
                {entity.organizationAdminUser.email}
              </Label>
            )}
          </Grid.Column>
        </Grid.Row>
      </Grid>
      <Divider />
      <Header size="small" style={{ marginBottom: '2em' }}>
        <Icon name="map" />
        <Header.Content>
          <T>Address</T>
        </Header.Content>
      </Header>
      <Grid columns={2} style={{ marginBottom: '1em' }}>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Street</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.address.street}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Postal code / city</T>
            </b>
          </Grid.Column>
          <Grid.Column>
            {entity.address.postalCode} {entity.address.city}
          </Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Region</T>
            </b>
          </Grid.Column>
          <Grid.Column>{entity.address.region}</Grid.Column>
        </Grid.Row>
        <Grid.Row style={{ padding: '0.5rem 0' }}>
          <Grid.Column width={2}>
            <b>
              <T>Country</T>
            </b>
          </Grid.Column>
          <Grid.Column>{country && country[1]}</Grid.Column>
        </Grid.Row>
      </Grid>
    </Fragment>
  );
};

export default DisplayOrganization;

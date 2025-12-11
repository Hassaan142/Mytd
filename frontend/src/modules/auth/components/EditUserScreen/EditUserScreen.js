//@flow
import React from 'react';
import { useDispatch } from 'react-redux';
import { Tab, Segment, Menu, Loader } from 'semantic-ui-react';
import { push } from 'connected-react-router';
import { T } from 'lib/lioness';
import { getUser } from 'modules/auth/actionCreators';
import * as actionCreators from 'modules/auth/actionCreators';
import Form from './Form';
import ConfigurationForm from './ConfigurationForm';
import type { Configuration, User } from 'modules/auth/typedefs';
import EditEntityScreen from 'modules/app/components/EditEntityScreen';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { useParams } from 'react-router-dom';

const EditUserScreen = () => {
  const dispatch = useDispatch();
  const { id } = useParams();
  const userEntity = useGlobalSWR(getUser(id));
  const onGotoChangePassword = () => dispatch(push(`/user/${id}/password`));

  const panes = [
    {
      menuItem: (
        <Menu.Item key="properties">
          <T>Base properties</T>
        </Menu.Item>
      ),
      // eslint-disable-next-line react/display-name
      render: () => (
        <Tab.Pane>
          <EditEntityScreen
            id={id}
            model="user"
            modelName={<T>User</T>}
            getSubTitle={(entity: User) => (entity ? `${entity.firstName} ${entity.lastName}` : '')}
            FormComponent={Form}
            updateAction={actionCreators.updateUser}
            getAction={actionCreators.getUser}
            onGotoChangePassword={onGotoChangePassword}
          />
        </Tab.Pane>
      ),
    },
    {
      menuItem: (
        <Menu.Item key="configuration">
          <T>Configuration</T>
        </Menu.Item>
      ),
      // TODO: Saving this form causes an error, reported [MYTD2-387]. Test this section later
      // eslint-disable-next-line react/display-name
      render: () => (
        <Tab.Pane>
          <EditEntityScreen
            id={null}
            model="configuration"
            modelName={<T>Configuration</T>}
            getSubTitle={() =>
              userEntity.isLoading ? (
                <Loader active size="tiny" inline />
              ) : (
                `${userEntity.data.firstName} ${userEntity.data.lastName}`
              )
            }
            FormComponent={ConfigurationForm}
            updateAction={(id: number, values: Configuration) =>
              actionCreators.updateConfiguration(values)
            }
            getAction={() => actionCreators.getConfiguration()}
          />
        </Tab.Pane>
      ),
    },
  ];

  return (
    <Segment basic>
      <Tab panes={panes} />
    </Segment>
  );
};

export default EditUserScreen;

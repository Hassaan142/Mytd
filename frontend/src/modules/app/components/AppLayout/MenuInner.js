//@flow
import React, { Fragment } from 'react';
import { T } from 'lib/lioness';
import { Link } from 'react-router-dom';
import { Menu, Loader, Label } from 'semantic-ui-react';
import type { User } from 'modules/auth/typedefs';
import type { JwtToken } from 'typedefs';
import type { Selection } from 'lib/comms_v2/typeDefs';
import { TaskStatusStats } from 'modules/tasks/typedefs';

type Props = {
  browserPath: string,
  tokenDecoded: JwtToken,
  userEntity: Selection<User>,
  onClickedMenu: string => void,
  userTasksStats: TaskStatusStats,
};

const menuItem = (
  path: string,
  label: React.Node,
  browserPath: string,
  callback: string => void
) => {
  return (
    <Menu.Item active={path === browserPath}>
      <Link to={path} onClick={() => callback && callback(path)}>
        {label}
      </Link>
    </Menu.Item>
  );
};

const MenuInner = (props: Props) => {
  const {
    browserPath,
    tokenDecoded,
    userEntity: { isLoading, data: { organization } = {} },
    onClickedMenu,
    userTasksStats,
  } = props;

  const nActiveUserTasks = (userTasksStats && userTasksStats.inProgress) || 0;

  return (
    <Menu.Menu>
      {menuItem('/measurements/new', <T>Upload</T>, browserPath, onClickedMenu)}
      {menuItem('/', <T>Overview map</T>, browserPath, onClickedMenu)}
      {menuItem('/measuring-instruments', <T>Measuring instruments</T>, browserPath, onClickedMenu)}
      {tokenDecoded.isSuperuser &&
        menuItem('/distributors', <T>Distributors</T>, browserPath, onClickedMenu)}
      {tokenDecoded.isDistributor &&
        menuItem('/customers', <T>Customers</T>, browserPath, onClickedMenu)}
      {menuItem(
        '/tasks',
        <Fragment>
          <T>Tasks</T>
          <Label
            style={{ top: '0em' }}
            color={nActiveUserTasks === 0 ? 'grey' : 'blue'}
            floating
            circular
            size={'mini'}
          >
            {nActiveUserTasks}
          </Label>
        </Fragment>,
        browserPath,
        onClickedMenu
      )}
      {(tokenDecoded.isSuperuser || tokenDecoded.isDistributor) &&
        menuItem('/postpaid-billing', <T>Postpaid Billing</T>, browserPath, onClickedMenu)}

      {tokenDecoded.isSuperuser &&
        menuItem('/system-info', <T>System</T>, browserPath, onClickedMenu)}
      {menuItem(
        `/${tokenDecoded.isDistributor ? 'distributor' : 'customer'}s/edit/${
          tokenDecoded.organizationId
        }`,
        isLoading ? <Loader active size="tiny" inline /> : organization && organization.name,
        browserPath,
        onClickedMenu
      )}
    </Menu.Menu>
  );
};

export default MenuInner;

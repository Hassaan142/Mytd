//@flow
import React from 'react';
import { Link } from 'react-router-dom';
import { Menu } from 'semantic-ui-react';
import Sidebar from 'react-sidebar';

import MenuInner from './MenuInner';
import type { User } from 'modules/auth/typedefs';
import type { JwtToken } from 'typedefs';
import type { Selection } from 'lib/comms_v2/typeDefs';
import { TaskStatusStats } from 'modules/tasks/typedefs';

type Props = {
  visible: boolean,
  children: React$Node,
  onHide: Function,
  browserPath: string,
  tokenDecoded: JwtToken,
  userEntity: Selection<User>,
  onClickedMenu: (string) => void,
  userTasksStats: TaskStatusStats,
};

//$FlowFixMe
const logoFilename = process.env.PUBLIC_URL + '/images/datacollect_logo.png';

const SidebarNavigation = (props: Props) => {
  const {
    browserPath,
    visible,
    tokenDecoded,
    userEntity,
    children,
    onClickedMenu,
    userTasksStats,
  } = props;
  return (
    <Sidebar
      open={visible}
      styles={{
        overlay: { opacity: 0 },
        sidebar: { opacity: 1, backgroundColor: '#fff', padding: 8 },
        content: { overflowX: 'hidden' },
      }}
      onSetOpen={onClickedMenu}
      sidebar={
        <div>
          <Link to="/">
            <img alt="Logo" src={logoFilename} />
          </Link>

          <div style={{ paddingLeft: 16, paddingTop: 8 }}>
            <Menu vertical text>
              <MenuInner
                browserPath={browserPath}
                tokenDecoded={tokenDecoded}
                userEntity={userEntity}
                onClickedMenu={onClickedMenu}
                userTasksStats={userTasksStats}
              />
            </Menu>
          </div>
        </div>
      }
    >
      {children}
    </Sidebar>
  );
};

export default SidebarNavigation;

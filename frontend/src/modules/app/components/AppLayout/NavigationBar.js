//@flow
import React from 'react';
import { Link } from 'react-router-dom';
import { T } from 'lib/lioness';
import { useLocation } from 'react-router-dom';
import { Dropdown, Menu, Icon } from 'semantic-ui-react';
import {
  BiggerThanMobile,
  BiggerThanTablet,
  SmallerThanTablet,
  SmallerThanDesktop,
} from 'modules/app/components/MediaQuery';
import LanguageChooser from 'modules/app/components/LanguageChooser';
import { MenuContainer } from './Styled';
import MenuInner from './MenuInner';
import type { User } from 'modules/auth/typedefs';
import type { JwtToken } from 'typedefs';
import type { Selection } from 'lib/comms_v2/typeDefs';
import type { TaskStatusStats } from 'modules/tasks/typedefs';

type Props = {
  tokenDecoded: JwtToken,
  userEntity: Selection<User>,
  onShowSidebar: () => {},
  onLogout: () => {},
  userTasksStats: TaskStatusStats,
};

// $FlowFixMe
const logoFilename = process.env.PUBLIC_URL + '/images/datacollect_logo.png';
// $FlowFixMe
const logoFilenameSmall = process.env.PUBLIC_URL + '/images/datacollect_logo_small.png';

const NavigationBar = (props: Props) => {
  const { tokenDecoded, userEntity, onShowSidebar, onLogout, userTasksStats } = props;
  const location = useLocation();

  return (
    <MenuContainer>
      <Menu attached="top" secondary>
        <SmallerThanDesktop>
          <Menu.Item onClick={onShowSidebar} style={{ marginRight: 0, paddingRight: 0 }}>
            <Icon name="bars" style={{ cursor: 'pointer' }} />
          </Menu.Item>
        </SmallerThanDesktop>

        <Menu.Item style={{ paddingTop: 4, paddingBottom: 0, paddingLeft: 4, paddingRight: 12 }}>
          <Link to="/">
            <SmallerThanTablet>
              <img alt="Logo" src={logoFilenameSmall} />
            </SmallerThanTablet>
            <BiggerThanMobile>
              <img alt="Logo" src={logoFilename} />
            </BiggerThanMobile>
          </Link>
        </Menu.Item>
        <BiggerThanTablet>
          <MenuInner
            browserPath={location.pathname}
            tokenDecoded={tokenDecoded}
            userEntity={userEntity}
            userTasksStats={userTasksStats}
          />
        </BiggerThanTablet>
        <Menu.Menu position="right">
          {!userEntity.isLoading && (
            <Dropdown item text={`${userEntity.data.firstName} ${userEntity.data.lastName}`}>
              <Dropdown.Menu>
                <Dropdown.Item>
                  <Link to={`/user/${userEntity.data.id}`}>{<T>Edit profile</T>}</Link>
                </Dropdown.Item>
                <Dropdown.Divider />
                <Dropdown.Item onClick={onLogout}>{<T>Log out</T>}</Dropdown.Item>
              </Dropdown.Menu>
            </Dropdown>
          )}
          <LanguageChooser compact />
        </Menu.Menu>
      </Menu>
    </MenuContainer>
  );
};

export default NavigationBar;

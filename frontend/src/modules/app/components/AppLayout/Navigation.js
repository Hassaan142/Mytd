import React from 'react';
import NavigationBar from './NavigationBar';
import BreadcrumbNavigation from '../BreadcrumbNavigation';
import SidebarNavigation from './SidebarNavigation';
import { useLocation } from 'react-router-dom';
import type { JwtToken } from 'typedefs';
import type { SWREntity } from 'lib/comms_v2/typeDefs';
import type { User } from 'modules/auth/typedefs';
import { useToggle } from 'modules/app/hooks';
import useBreadcrumbs from 'use-react-router-breadcrumbs';
import routes from 'lib/breadcrumbs';
import { useGlobalSWR } from 'lib/comms_v2/useGlobalSWR';
import { getUserTaskStats } from 'modules/tasks/actionCreators';
import { useEffect, useRef, useState } from 'react';
import { logOut } from 'modules/auth/workflow';
import { useSWRConfig } from 'swr';
import { useDispatch } from 'react-redux';

type Props = {
  tokenDecoded: JwtToken,
  userEntity: SWREntity<User>,
};

const Navigation = (props: Props) => {
  const { tokenDecoded, userEntity } = props;
  const [toggleSidebarOn, , onShowSidebar, onHideSidebar] = useToggle();
  const location = useLocation();
  const breadcrumbs = useBreadcrumbs(routes, { disableDefaults: true });
  const { cache: swrCache } = useSWRConfig();
  const dispatch = useDispatch();
  const onLogout = () => logOut(dispatch, swrCache);

  // User Tasks management
  const userTasksStatsEntity = useGlobalSWR(getUserTaskStats());
  useEffect(() => {
    if (process.env.NODE_ENV === 'development') return;
    const interval = setInterval(() => {
      userTasksStatsEntity.mutate();
    }, 5000);
    return () => interval && clearInterval(interval);
  }, [userTasksStatsEntity]);

  // Enforce height
  const [mainDivHeight, setMainDivHeight] = useState(0);
  const navBarAndBreadcrumbsRef: { current: HTMLElement } = useRef(null);
  useEffect(() => {
    if (!navBarAndBreadcrumbsRef.current?.children.length) return;
    let height = 0;

    height += navBarAndBreadcrumbsRef.current?.children[0].offsetHeight;

    const breadcrumbsBar = navBarAndBreadcrumbsRef.current?.children[1];
    height += breadcrumbsBar.offsetHeight;

    const computedStyles = window.getComputedStyle(breadcrumbsBar);
    height += parseFloat(computedStyles.getPropertyValue('margin-top'));
    height += parseFloat(computedStyles.getPropertyValue('margin-bottom'));
    height !== mainDivHeight && setMainDivHeight(height);
  }, [mainDivHeight, navBarAndBreadcrumbsRef.current?.children]);

  return (
    <div style={{ height: mainDivHeight }}>
      <SidebarNavigation
        browserPath={location.pathname}
        tokenDecoded={tokenDecoded}
        userEntity={userEntity}
        visible={toggleSidebarOn}
        onHide={onHideSidebar}
        onClickedMenu={onHideSidebar}
        userTasksStats={userTasksStatsEntity.data && userTasksStatsEntity.data}
      >
        <div ref={navBarAndBreadcrumbsRef}>
          <NavigationBar
            tokenDecoded={tokenDecoded}
            userEntity={userEntity}
            onLogout={onLogout}
            onShowSidebar={onShowSidebar}
            userTasksStats={userTasksStatsEntity.data && userTasksStatsEntity.data}
          />
          {breadcrumbs && <BreadcrumbNavigation breadcrumbs={breadcrumbs} />}
        </div>
      </SidebarNavigation>
    </div>
  );
};
export default Navigation;
